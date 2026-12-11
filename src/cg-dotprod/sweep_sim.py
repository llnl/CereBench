#!/usr/bin/env python3
"""Simulated K sweep of the CG dot-product benchmarks.

Every (variant, grid, K, B) configuration is built and simulated in its own
scratch directory under build/, its timing CSVs and sim stats are copied into
the results directory, and the scratch directory is deleted straight away, so
disk use stays at one configuration's worth no matter how big the sweep is.

Run inside the cerebras-env shell, e.g.

    python3 sweep_sim.py --grids 16x16,32x32 \
        --k-values 1,2,4,8,16,32,64,128,256,512,1024 --b-values 1,2,4

Re-running with the same --results-dir skips configurations that already have
a row in summary.csv, so an interrupted sweep can be resumed.
"""

import argparse
import csv
import json
import shutil
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path

CG_DIR = Path(__file__).resolve().parent
REPO = CG_DIR.parent.parent

# one subdir per variant under cg-dotprod/kernels
VARIANTS = sorted(p.name for p in (CG_DIR / "kernels").iterdir() if p.is_dir())

KEEP_FILES = (
    "timings-sim.csv",
    "timings-sim-per-pe.csv",
    "timings-sim-extrema.csv",
    "sim_stats.json",
    "xy-two-phase-allreduce-sim-err.log",
)

METRICS = [
    "start_spread", "compute_x1_fused", "root_remaining_reduction",
    "all_pe_remaining_reduction_return", "broadcast_from_root",
    "remaining_collective", "dotprod_total", "max_local_compute_x1_fused",
    "max_local_remaining_reduction", "max_local_post_reduction",
    "max_local_remaining_collective", "root_local_remaining_reduction",
]

SUMMARY_FIELDS = [
    "variant", "w", "h", "k", "b", "status", "sim_cycles", "stop_cause",
    *METRICS, "wall_seconds", "peak_scratch_mb", "note",
]


def parse_list(text, kind=int):
    return [kind(v) for v in text.split(",") if v.strip()]


def parse_grids(text):
    grids = []
    for item in text.split(","):
        w, h = item.lower().split("x")
        grids.append((int(w), int(h)))
    return grids


def isqrt_round(n):
    return max(1, int(n ** 0.5 + 0.5))


def dir_size_mb(path):
    total = 0
    for p in path.rglob("*"):
        if p.is_file():
            total += p.stat().st_size
    return total / 2**20


def free_gb(path):
    return shutil.disk_usage(path).free / 2**30


def done_keys(summary_path):
    keys = set()
    if summary_path.is_file():
        with summary_path.open(newline="") as f:
            for row in csv.DictReader(f):
                keys.add((row["variant"], int(row["w"]), int(row["h"]),
                          int(row["k"]), int(row["b"])))
    return keys


def append_row(summary_path, row):
    new = not summary_path.is_file()
    with summary_path.open("a", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=SUMMARY_FIELDS)
        if new:
            writer.writeheader()
        writer.writerow({k: row.get(k, "") for k in SUMMARY_FIELDS})


def read_metrics(timings_csv):
    metrics = {}
    with timings_csv.open(newline="") as f:
        for row in csv.DictReader(f):
            metrics[row["metric"]] = int(float(row["cycles"]))
    return metrics


def run_one(args, variant, w, h, k, b, scratch_root, out_root):
    tag = f"W{w}_H{h}_K{k}_B{b}"
    work = scratch_root / variant / tag
    keep = out_root / variant / tag

    row = {"variant": variant, "w": w, "h": h, "k": k, "b": b}

    # per-pe working set: matrix[B,K] plus xvec[B,K] fp32
    data_bytes = 2 * b * k * 4
    if data_bytes > args.pe_data_budget:
        row.update(status="skipped_sram",
                   note=f"{data_bytes} B/PE > budget {args.pe_data_budget}")
        return row

    if free_gb(scratch_root) < args.min_free_gb:
        raise SystemExit(
            f"only {free_gb(scratch_root):.1f} GB free under {scratch_root}, "
            f"need {args.min_free_gb}; stopping before {variant} {tag}"
        )

    # cg-dotprod's Makefile stages the build dir (symlinked sources plus
    # this variant's kernels) and runs the build there
    shutil.rmtree(work, ignore_errors=True)
    work.mkdir(parents=True)

    # generous cycle cap: the local dot product is ~B*K MACs per PE and the
    # chain reduction walks the whole grid
    sim_cycles = args.sim_cycles or (200_000 + 16 * b * k + 400 * (w + h) * b)

    sim_flags = f"threads={args.threads}" if args.threads > 1 else ""
    if args.sim_flags:
        sim_flags = f"{sim_flags} {args.sim_flags}".strip()

    command = [
        "make", "-C", str(CG_DIR), f"VARIANT={variant}", f"BUILD_DIR={work}",
        "test", "MODE=sim", "CONTAINER_BIN=",
        f"W={w}", f"H={h}", f"M={b}", f"N={w * h * k}", f"B={b}", f"K={k}",
        f"SX={args.sx or isqrt_round(w)}", f"SY={args.sy or isqrt_round(h)}",
        f"INPUT_MODE={args.input_mode}", f"SIM_CYCLES={sim_cycles}",
        f"SIM_FLAGS={sim_flags}",
    ]

    t0 = time.time()
    log = work / "sweep-make.log"
    with log.open("w") as f:
        proc = subprocess.run(command, stdout=f,
                              stderr=subprocess.STDOUT)
    row["wall_seconds"] = f"{time.time() - t0:.1f}"
    row["peak_scratch_mb"] = f"{dir_size_mb(work):.1f}"
    row["sim_cycles"] = sim_cycles

    stats = work / "sim_stats.json"
    if stats.is_file():
        s = json.loads(stats.read_text())
        row["stop_cause"] = s.get("sim_stop_cause", "")
        row["sim_cycles"] = s.get("cycle_count", sim_cycles)

    timings = work / "timings-sim.csv"
    if proc.returncode == 0 and timings.is_file():
        metrics = read_metrics(timings)
        row.update({m: metrics[m] for m in METRICS if m in metrics})
        row["status"] = "ok"
        if "idle" not in str(row.get("stop_cause", "")).lower():
            row["status"] = "ok_check_stop"
    else:
        row["status"] = f"failed_rc{proc.returncode}"
        tail = log.read_text(errors="replace").splitlines()[-3:]
        row["note"] = " | ".join(tail)[:300]

    keep.mkdir(parents=True, exist_ok=True)
    for name in (*KEEP_FILES, "sweep-make.log"):
        f = work / name
        if f.is_file():
            shutil.copy2(f, keep / name)

    if not args.keep_scratch:
        shutil.rmtree(work, ignore_errors=True)

    return row


def main():
    p = argparse.ArgumentParser(description=__doc__,
                                formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--grids", default="16x16")
    p.add_argument("--k-values", default="1,2,4,8,16,32,64,128,256,512,1024")
    p.add_argument("--b-values", default="1,2,4")
    # the partial-fusion kernels give wrong dot products for K > 1 (seen
    # 2026-12-03), so they are opt-in until that is fixed
    p.add_argument("--variants", default="chain,two_phase")
    p.add_argument("--sx", type=int, default=0)
    p.add_argument("--sy", type=int, default=0)
    p.add_argument("--input-mode", default="pattern")
    p.add_argument("--threads", type=int, default=1)
    p.add_argument("--sim-cycles", type=int, default=0,
                   help="0 picks a cap from B, K and the grid size")
    p.add_argument("--sim-flags", default="")
    p.add_argument("--pe-data-budget", type=int, default=40 * 1024,
                   help="bytes per PE allowed for matrix+xvec (SRAM is 48 KB "
                        "including code and buffers)")
    p.add_argument("--min-free-gb", type=float, default=10.0)
    p.add_argument("--scratch-dir", default=str(REPO / "build" / "cg-k-sweep-sim"))
    p.add_argument("--results-dir")
    p.add_argument("--keep-scratch", action="store_true")
    args = p.parse_args()

    variants = parse_list(args.variants, str)
    for v in variants:
        if v not in VARIANTS:
            raise SystemExit(f"unknown variant {v}; pick from {', '.join(VARIANTS)}")

    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    out_root = Path(args.results_dir or REPO / "results" / f"cg_k_sweep_sim_{stamp}")
    out_root.mkdir(parents=True, exist_ok=True)
    scratch_root = Path(args.scratch_dir)
    scratch_root.mkdir(parents=True, exist_ok=True)

    summary = out_root / "summary.csv"
    finished = done_keys(summary)

    (out_root / "configuration.json").write_text(json.dumps(
        {**vars(args), "results_dir": str(out_root), "started": stamp},
        indent=2))

    configs = [(v, w, h, k, b)
               for (w, h) in parse_grids(args.grids)
               for k in parse_list(args.k_values)
               for b in parse_list(args.b_values)
               for v in variants]

    print(f"{len(configs)} configurations -> {out_root}")
    for i, (v, w, h, k, b) in enumerate(configs, 1):
        if (v, w, h, k, b) in finished:
            continue
        print(f"[{i}/{len(configs)}] {v} W={w} H={h} K={k} B={b} ...",
              end=" ", flush=True)
        row = run_one(args, v, w, h, k, b, scratch_root, out_root)
        append_row(summary, row)
        print(f"{row['status']} total={row.get('dotprod_total', '')} "
              f"({row.get('wall_seconds', '-')} s, "
              f"{row.get('peak_scratch_mb', '-')} MB scratch)")

    print(f"done: {summary}")


if __name__ == "__main__":
    sys.exit(main())
