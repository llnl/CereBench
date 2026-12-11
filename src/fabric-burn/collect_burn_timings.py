#!/usr/bin/env python3
"""Collect per-PE timing variance for the burn benchmarks.

Reads the per-PE 48-bit timer snapshots fetched from the grid region
(uint16 words in "y x n" order), reassembles the 48-bit counters,
auto-detects the free-running counter direction, computes
wraparound-safe per-PE durations and writes:

  --summary   one row per duration metric with variance statistics
  --per-pe    one row per PE with raw counters and durations
  --heatmap   spatial CSV grid (rows y=H-1..0, cols x) of the
              measured duration, for heatmap plotting
"""

import argparse
import csv
from pathlib import Path

import numpy as np

COUNTER_BITS = 48
COUNTER_MOD = np.uint64(1 << COUNTER_BITS)
COUNTER_MASK = np.uint64((1 << COUNTER_BITS) - 1)


def load_words(path, expected, label):
    data = np.fromfile(path, dtype="<u2")
    if data.size != expected:
        raise SystemExit(
            f"{label}: expected {expected} uint16 words, "
            f"found {data.size}"
        )
    return data


def snapshot(words, offset):
    return (
        words[..., offset].astype(np.uint64)
        | (words[..., offset + 1].astype(np.uint64) << 16)
        | (words[..., offset + 2].astype(np.uint64) << 32)
    )


def elapsed(start, stop, direction):
    if direction == "down":
        return (start + COUNTER_MOD - stop) & COUNTER_MASK
    return (stop + COUNTER_MOD - start) & COUNTER_MASK


def choose_direction(stamps):
    names = list(stamps)
    scores = {}
    for direction in ("down", "up"):
        worst = 0
        for first, second in zip(names, names[1:]):
            interval = elapsed(
                stamps[first], stamps[second], direction
            )
            worst = max(worst, int(interval.max()))
        scores[direction] = worst
    return min(scores, key=scores.get)


def stats(values):
    values = values.astype(np.float64)
    mean = float(values.mean())
    std = float(values.std())
    return {
        "count": int(values.size),
        "mean": mean,
        "pstdev": std,
        "cv": std / mean if mean else float("nan"),
        "min": float(values.min()),
        "max": float(values.max()),
        "p5": float(np.percentile(values, 5)),
        "p50": float(np.percentile(values, 50)),
        "p95": float(np.percentile(values, 95)),
    }


def extremum(values, mode):
    flat = int(np.argmin(values) if mode == "min" else np.argmax(values))
    y, x = np.unravel_index(flat, values.shape)
    return int(x), int(y)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--w", type=int, required=True)
    parser.add_argument("--h", type=int, required=True)
    parser.add_argument(
        "--stamps",
        default="reference,warmup_end,start,stop",
        help="comma-separated timestamp names in chronological order",
    )
    parser.add_argument("--timestamps", required=True)
    parser.add_argument("--summary", required=True)
    parser.add_argument("--per-pe", required=True)
    parser.add_argument("--heatmap")
    parser.add_argument("--clock-mhz", type=float, default=850.0)
    parser.add_argument(
        "--ops-per-pe",
        type=int,
        default=0,
        help="work units per PE inside the measured pass "
        "(enables a throughput column)",
    )
    parser.add_argument("--ops-unit", default="ops")
    parser.add_argument(
        "--counter-direction",
        choices=["auto", "down", "up"],
        default="auto",
    )
    args = parser.parse_args()

    W, H = args.w, args.h
    names = [n.strip() for n in args.stamps.split(",") if n.strip()]

    for required in ("reference", "start", "stop"):
        if required not in names:
            raise SystemExit(
                f"stamps must include '{required}': got {names}"
            )

    words = load_words(
        args.timestamps,
        H * W * 3 * len(names),
        "timestamps",
    ).reshape(H, W, 3 * len(names))

    stamps = {
        name: snapshot(words, 3 * index)
        for index, name in enumerate(names)
    }

    direction = args.counter_direction
    if direction == "auto":
        direction = choose_direction(stamps)

    durations = {}

    if "warmup_end" in names:
        durations["warmup"] = elapsed(
            stamps["reference"], stamps["warmup_end"], direction
        )
    durations["measured"] = elapsed(
        stamps["start"], stamps["stop"], direction
    )
    if "mid" in names:
        durations["first_half"] = elapsed(
            stamps["start"], stamps["mid"], direction
        )
        durations["second_half"] = elapsed(
            stamps["mid"], stamps["stop"], direction
        )

    measured = durations["measured"]
    if int(measured.max()) >= (1 << COUNTER_BITS) // 4:
        raise SystemExit(
            "Implausibly large duration. Try the other "
            "counter direction."
        )

    summary_path = Path(args.summary)
    per_pe_path = Path(args.per_pe)
    heatmap_path = (
        Path(args.heatmap)
        if args.heatmap
        else summary_path.with_name(
            summary_path.stem + "-heatmap.csv"
        )
    )

    for path in (summary_path, per_pe_path, heatmap_path):
        path.parent.mkdir(parents=True, exist_ok=True)

    with summary_path.open("w", newline="") as output:
        writer = csv.writer(output)
        writer.writerow(
            [
                "duration",
                "pes",
                "mean_cycles",
                "pstdev_cycles",
                "cv",
                "min_cycles",
                "max_cycles",
                "p5_cycles",
                "p50_cycles",
                "p95_cycles",
                "mean_us",
                "min_pe_x",
                "min_pe_y",
                "max_pe_x",
                "max_pe_y",
                "ops_per_pe",
                "ops_unit",
                "mean_ops_per_cycle",
                "counter_direction",
            ]
        )
        for name, values in durations.items():
            s = stats(values)
            min_x, min_y = extremum(values, "min")
            max_x, max_y = extremum(values, "max")
            throughput = ""
            if args.ops_per_pe and name == "measured":
                throughput = f"{args.ops_per_pe / s['mean']:.6f}"
            writer.writerow(
                [
                    name,
                    s["count"],
                    f"{s['mean']:.3f}",
                    f"{s['pstdev']:.3f}",
                    f"{s['cv']:.6f}",
                    int(s["min"]),
                    int(s["max"]),
                    f"{s['p5']:.1f}",
                    f"{s['p50']:.1f}",
                    f"{s['p95']:.1f}",
                    f"{s['mean'] / args.clock_mhz:.6f}",
                    min_x,
                    min_y,
                    max_x,
                    max_y,
                    args.ops_per_pe if name == "measured" else "",
                    args.ops_unit if name == "measured" else "",
                    throughput,
                    direction,
                ]
            )

    with per_pe_path.open("w", newline="") as output:
        writer = csv.writer(output)
        header = ["x", "y"]
        header += [f"{name}_counter" for name in names]
        header += [f"{name}_cycles" for name in durations]
        if args.ops_per_pe:
            header += [f"ops_per_cycle_{args.ops_unit}"]
        writer.writerow(header)
        for y in range(H):
            for x in range(W):
                row = [x, y]
                row += [int(stamps[name][y, x]) for name in names]
                row += [
                    int(values[y, x]) for values in durations.values()
                ]
                if args.ops_per_pe:
                    cycles = int(measured[y, x])
                    row.append(
                        f"{args.ops_per_pe / cycles:.6f}"
                        if cycles
                        else ""
                    )
                writer.writerow(row)

    with heatmap_path.open("w", newline="") as output:
        writer = csv.writer(output)
        writer.writerow(["y"] + [f"x{x}" for x in range(W)])
        for y in range(H - 1, -1, -1):
            writer.writerow(
                [y] + [int(measured[y, x]) for x in range(W)]
            )

    print(f"Counter direction: {direction}")
    print(
        f"{'duration':12s} {'mean':>10s} {'pstdev':>10s} "
        f"{'cv':>10s} {'min':>10s} {'max':>10s}"
    )
    for name, values in durations.items():
        s = stats(values)
        print(
            f"{name:12s} {s['mean']:10.1f} {s['pstdev']:10.3f} "
            f"{s['cv']:10.6f} {int(s['min']):10d} {int(s['max']):10d}"
        )
    if args.ops_per_pe:
        s = stats(measured)
        print(
            f"throughput: {args.ops_per_pe / s['mean']:.3f} "
            f"{args.ops_unit}/cycle/PE (mean)"
        )
    print(f"Wrote {summary_path}")
    print(f"Wrote {per_pe_path}")
    print(f"Wrote {heatmap_path}")


if __name__ == "__main__":
    main()
