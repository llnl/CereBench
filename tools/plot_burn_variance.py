#!/usr/bin/env python3
"""Plot per-PE variance figures for the burn benchmark family.

Reads the `timings-*-per-pe.csv` files produced by compute-burn /
memory-burn / fabric-burn and renders, for every duration column
(warmup_cycles, measured_cycles, first_half_cycles, ...):

  * a spatial heatmap of per-PE timing deviation from the median
    (blue-white-red, centred at zero), with per-cell deviation
    annotations when the grid is small
  * a distribution histogram (with KDE) of the per-PE cycles,
    annotated with mean / median / p5 / p95

Each input CSV becomes one figure (PNG + PDF), sized for a two-column
paper (7.2 in wide).

Styling: seaborn theme (`paper` context), colourblind-safe palettes
(seaborn `colorblind` for lines/fills, the blue-white-red `vlag`
diverging map for heatmaps — red/blue remains distinguishable under
deuteranopia/protanopia, unlike red/green maps).

Point it at per-pe CSVs themselves, at a benchmark directory
containing them, or at a whole results/<timestamp>/ tree.

Usage:
    python3 plot_burn_variance.py PATH [PATH ...] [--output-dir DIR]
                                    [--clock-mhz 850] [--font-scale 1.25]

Requires matplotlib, numpy and seaborn. Inside the cerebras-env shell
matplotlib/numpy are preinstalled; pull seaborn in with

    nix shell nixpkgs#python311Packages.seaborn -c python3 tools/plot_burn_variance.py ...
"""

import argparse
import csv
import sys
from pathlib import Path

try:
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib.ticker import MaxNLocator
except ImportError:  # pragma: no cover
    print("error: matplotlib is required", file=sys.stderr)
    sys.exit(1)

try:
    import numpy as np
    import seaborn as sns
except ImportError:  # pragma: no cover
    print(
        "error: numpy and seaborn are required; e.g.\n"
        "  nix shell nixpkgs#python311Packages.seaborn -c python3 "
        "tools/plot_burn_variance.py ...",
        file=sys.stderr,
    )
    sys.exit(1)


# paper-grade defaults: every piece of text >= 8 pt at final size
RC_PARAMS = {
    "font.size": 9,
    "axes.titlesize": 10,
    "axes.labelsize": 9,
    "xtick.labelsize": 8,
    "ytick.labelsize": 8,
    "legend.fontsize": 8,
    "figure.titlesize": 12,
}

# skip per-cell annotations and the colorbar when the grid is more
# uniform than this (nothing to see; annotations would just smear)
UNIFORM_CV = 1e-6


def find_csvs(paths):
    """Expand user-supplied paths to a list of per-pe CSV files."""
    csvs = []
    for raw in paths:
        path = Path(raw)
        if path.is_file():
            csvs.append(path)
        elif path.is_dir():
            found = sorted(path.glob("timings-*-per-pe.csv"))
            found += sorted(path.glob("*/artifacts/timings-*-per-pe.csv"))
            found += sorted(path.glob("*/*/artifacts/timings-*-per-pe.csv"))
            # cerebench runs: results/<run>/configs/<tag>/
            found += sorted(path.glob("configs/*/timings-*-per-pe.csv"))
            found += sorted(path.glob("*/configs/*/timings-*-per-pe.csv"))
            if not found:
                print(f"warning: no timings-*-per-pe.csv under {path}", file=sys.stderr)
            csvs.extend(found)
        else:
            print(f"warning: {path} does not exist", file=sys.stderr)
    # de-duplicate, keep order
    seen = set()
    unique = []
    for item in csvs:
        if item not in seen:
            seen.add(item)
            unique.append(item)
    return unique


def read_per_pe(path):
    """Read a per-pe CSV -> (rows, duration_columns).

    Duration columns are every numeric column ending in `_cycles`;
    the raw 48-bit counter snapshots are ignored.
    """
    with path.open(newline="") as file:
        reader = csv.DictReader(file)
        fields = reader.fieldnames or []
        rows = list(reader)

    if "x" not in fields or "y" not in fields:
        raise ValueError(f"{path}: missing x/y columns")

    duration_cols = [
        name for name in fields if name.endswith("_cycles") and not name.endswith("_counter")
    ]
    if not duration_cols:
        raise ValueError(f"{path}: no *_cycles columns found")

    return rows, duration_cols


def render(csv_path, rows, duration_cols, output_dir, clock_mhz, stem):
    xs = np.array([int(r["x"]) for r in rows])
    ys = np.array([int(r["y"]) for r in rows])
    w = int(xs.max()) + 1
    h = int(ys.max()) + 1

    # seaborn colourblind palette (Okabe-Ito derived): safe for
    # deuteranopia/protanopia/tritanopia
    palette = sns.color_palette("colorblind")
    hist_color = palette[0]
    mean_color = palette[3]     # red
    median_color = palette[1]   # orange
    quantile_color = "#555555"

    n = len(duration_cols)
    figure, axes = plt.subplots(
        n,
        2,
        figsize=(7.2, 2.6 * n + 0.7),
        squeeze=False,
        gridspec_kw={"width_ratios": [1, 1]},
    )

    for row_index, column in enumerate(duration_cols):
        values = np.array([float(r[column]) for r in rows])

        # ---- spatial heatmap ----
        grid = np.full((h, w), np.nan)
        grid[ys, xs] = values

        mean = values.mean()
        std = values.std()
        cv = std / mean if mean else float("nan")
        median = float(np.median(values))

        axis = axes[row_index][0]
        # deviation from the median, in percent: signed quantity shown
        # on a blue-white-red diverging map centred at zero. Red/blue
        # (unlike red/green) stays distinguishable under common colour
        # vision deficiencies.
        deviation = (grid - median) / median * 100.0
        axis.set_title(
            f"{column}\n"
            f"mean {mean:,.0f} cyc · σ {std:,.1f} · CV {cv * 100:.3f}%",
            loc="left",
        )

        if cv < UNIFORM_CV:
            # uniform grid (expected for compute/memory-burn in the
            # simulator): no colormap, no cell annotations, no
            # colorbar -- just state the fact
            axis.imshow(
                np.zeros_like(grid),
                origin="lower",
                cmap="vlag",
                vmin=-1,
                vmax=1,
                interpolation="nearest",
            )
            axis.text(
                0.5,
                0.5,
                f"uniform\nall {values.size} PEs = {mean:,.0f} cycles\n(CV = 0)",
                ha="center",
                va="center",
                transform=axis.transAxes,
                bbox={"facecolor": "white", "edgecolor": "none", "alpha": 0.9, "pad": 4,
                     "boxstyle": "round,pad=0.4"},
            )
        else:
            spread = max(np.nanmax(deviation), -np.nanmin(deviation), 1e-9)
            image = axis.imshow(
                deviation,
                origin="lower",
                cmap="vlag",
                vmin=-spread,
                vmax=spread,
                interpolation="nearest",
            )
            bar = figure.colorbar(image, ax=axis, fraction=0.046, pad=0.04)
            bar.set_label("deviation from median (%)")

            # annotate cells with the deviation in percent (matches
            # the colormap; short enough not to overlap)
            if w <= 24 and h <= 24:
                for yy in range(h):
                    for xx in range(w):
                        dev = deviation[yy, xx]
                        if not np.isnan(dev):
                            # white text only when the cell's actual
                            # face colour is dark (relative luminance)
                            red, green, blue, _ = image.cmap(image.norm(dev))
                            luminance = 0.2126 * red + 0.7152 * green + 0.0722 * blue
                            axis.text(
                                xx,
                                yy,
                                f"{dev:+.1f}",
                                ha="center",
                                va="center",
                                fontsize=5,
                                color="white" if luminance < 0.45 else "black",
                            )

        axis.set_xlabel("PE x")
        axis.set_ylabel("PE y")
        axis.grid(False)  # whitegrid lines would strike through cell annotations
        axis.yaxis.set_major_locator(MaxNLocator(integer=True))

        # ---- distribution histogram + KDE ----
        axis = axes[row_index][1]
        sns.histplot(
            values,
            bins=min(48, max(10, values.size // 2)),
            color=hist_color,
            alpha=0.7,
            kde=values.size >= 16 and cv >= UNIFORM_CV,
            ax=axis,
        )
        axis.axvline(
            mean, color=mean_color, linestyle="--", linewidth=1.5, label=f"mean {mean:,.0f}"
        )
        axis.axvline(
            median, color=median_color, linestyle=":", linewidth=1.5, label=f"median {median:,.0f}"
        )
        p5, p95 = np.percentile(values, [5, 95])
        axis.axvline(p5, color=quantile_color, linewidth=1, label=f"p5 {p5:,.0f}")
        axis.axvline(p95, color=quantile_color, linewidth=1, label=f"p95 {p95:,.0f}")
        axis.set_title(f"distribution ({values.size} PEs)", loc="left")
        axis.set_xlabel("cycles")
        axis.set_ylabel("PEs")
        axis.ticklabel_format(axis="x", useOffset=False, style="plain")
        axis.legend()
        axis.grid(alpha=0.3)

    figure.suptitle(f"{stem} — per-PE timing variance @ {clock_mhz:g} MHz")
    figure.tight_layout(rect=(0, 0, 1, 0.97))

    png = output_dir / f"{stem}.png"
    pdf = output_dir / f"{stem}.pdf"
    figure.savefig(png, dpi=300, bbox_inches="tight")
    figure.savefig(pdf, bbox_inches="tight")
    plt.close(figure)
    return png


def main():
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("paths", nargs="+", help="per-pe CSVs, benchmark dirs, or results/<ts> dirs")
    parser.add_argument("--output-dir", help="where to write figures (default: alongside each CSV)")
    parser.add_argument("--clock-mhz", type=float, default=850.0)
    parser.add_argument(
        "--font-scale",
        type=float,
        default=1.25,
        help="seaborn font scale multiplier (default 1.25; 1.0 = 8-9 pt base)",
    )
    args = parser.parse_args()

    # seaborn paper theme with bumped font scale for two-column figures
    sns.set_theme(
        style="whitegrid",
        context="paper",
        font_scale=args.font_scale,
        rc=RC_PARAMS,
    )

    csvs = find_csvs(args.paths)
    if not csvs:
        print("error: no per-pe CSV files found", file=sys.stderr)
        sys.exit(1)

    written = []
    for csv_path in csvs:
        try:
            rows, duration_cols = read_per_pe(csv_path)
        except ValueError as error:
            print(f"warning: skipping {csv_path}: {error}", file=sys.stderr)
            continue

        output_dir = Path(args.output_dir) if args.output_dir else csv_path.parent
        output_dir.mkdir(parents=True, exist_ok=True)

        # stem: benchmark name + target, e.g. fabric-burn-wse
        parts = csv_path.parts
        stem = csv_path.name[len("timings-") : -len("-per-pe.csv")]
        for marker, name in reversed(list(enumerate(parts))):
            if name == "artifacts" and marker > 0:
                stem = f"{parts[marker - 1]}-{stem}"
                break

        png = render(csv_path, rows, duration_cols, output_dir, args.clock_mhz, stem)
        written.append(png)
        print(f"{csv_path} -> {png}")

    print(f"\n{len(written)} figure(s) written")


if __name__ == "__main__":
    main()
