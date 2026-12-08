"""Rebuild the benchmark SVGs from the recorded measurements."""

from collections.abc import Sequence
from csv import DictReader
from pathlib import Path

import matplotlib
from matplotlib import pyplot as plt
from matplotlib.axes import Axes
from matplotlib.figure import Figure
from matplotlib.patches import Patch

_HERE = Path(__file__).resolve().parent
_BG = "#101923"
_TEXT = "#eef7fb"
_MUTED = "#afc0d0"
_PAPILIO = "#50e1ce"
_REFERENCE = "#9ca7da"


def chart(
    axis: Axes,
    rows: Sequence[dict[str, str]],
    fields: tuple[str, str],
    label: str,
    decimals: int,
) -> None:
    labels = [row["workload"] for row in rows]
    series = [[float(row[field]) for row in rows] for field in fields]
    high = max(max(values) for values in series)
    positions = range(len(rows))
    for values, offset, color in zip(series, (-0.19, 0.19), (_PAPILIO, _REFERENCE)):
        bars = axis.barh([y + offset for y in positions], values, 0.30, color=color)
        axis.bar_label(bars, fmt=f"%.{decimals}f", padding=4, color=_TEXT, fontsize=9)
    axis.set_yticks(positions, labels)
    axis.set_xlim(0, high * 1.27)
    axis.set_xlabel(label, color=_MUTED, labelpad=5)
    axis.invert_yaxis()
    axis.tick_params(axis="both", colors=_MUTED, labelsize=9, length=0)
    axis.set_axisbelow(True)
    axis.xaxis.grid(True, color="#283645", linewidth=0.7)
    for spine in axis.spines.values():
        spine.set_visible(False)


def save(
    figure: Figure, name: str, title: str, subtitle: str, labels: tuple[str, str]
) -> None:
    figure.suptitle(title, x=0.035, y=0.955, ha="left", fontsize=20, weight="bold")
    figure.text(0.035, 0.87, subtitle, color=_MUTED, fontsize=10)
    figure.legend(
        handles=[
            Patch(facecolor=_PAPILIO, label=labels[0]),
            Patch(facecolor=_REFERENCE, label=labels[1]),
        ],
        loc="lower left",
        bbox_to_anchor=(0.026, 0.01),
        frameon=False,
        ncols=2,
    )
    target = _HERE / "charts" / f"{name}.svg"
    figure.savefig(
        target, metadata={"Title": title, "Description": subtitle, "Date": None}
    )
    lines = target.read_text(encoding="utf-8").splitlines()
    target.write_text(
        "\n".join(line.rstrip() for line in lines) + "\n", encoding="utf-8"
    )
    plt.close(figure)


def main() -> None:
    matplotlib.rcParams.update(
        {
            "figure.facecolor": _BG,
            "axes.facecolor": _BG,
            "text.color": _TEXT,
            "font.family": "DejaVu Sans",
            "svg.hashsalt": "papilio-cache-benchmarks",
        }
    )
    with (_HERE / "results.csv").open(newline="", encoding="utf-8") as source:
        rows = list(DictReader(source))
    (_HERE / "charts").mkdir(exist_ok=True)
    latency = ("papilio_p50_ms", "comparison_p50_ms")

    fig, (left, right) = plt.subplots(1, 2, figsize=(11, 3.9))
    fig.subplots_adjust(left=0.14, right=0.97, top=0.72, bottom=0.22, wspace=0.70)
    chart(
        left, [r for r in rows if r["scenario"] == "single"], latency, "ms per call", 3
    )
    chart(
        right, [r for r in rows if r["scenario"] == "burst"], latency, "ms per burst", 3
    )
    save(
        fig,
        "single-key",
        "Single-key cache decorators",
        "Median latency · same local Redis and client · lower is better",
        ("Papilio Cache", "py-cachify"),
    )

    fig, (left, right) = plt.subplots(1, 2, figsize=(11, 3.9))
    fig.subplots_adjust(left=0.19, right=0.97, top=0.72, bottom=0.22, wspace=0.70)
    grouped = [r for r in rows if r["scenario"] == "grouped"]
    chart(left, grouped, latency, "ms per lookup", 3)
    chart(right, grouped, ("papilio_loads", "comparison_loads"), "loader calls", 0)
    save(
        fig,
        "grouped",
        "One grouped lookup, 32 keys",
        "Papilio @cache_many vs. 32 concurrent py-cachify @cached calls",
        ("Papilio Cache", "py-cachify"),
    )

    fig, axis = plt.subplots(figsize=(11, 3.9))
    fig.subplots_adjust(left=0.20, right=0.95, top=0.77, bottom=0.24)
    commands = [r for r in rows if r["scenario"] == "commands"]
    chart(axis, commands, latency, "ms per operation on 32 keys", 3)
    save(
        fig,
        "redis-commands",
        "Bulk Redis commands",
        "Same Papilio Redis client · median latency · lower is better",
        ("One grouped call", "32 individual calls"),
    )


if __name__ == "__main__":
    main()
