#!/usr/bin/env python3
"""turn the probe dump into a per-register table and a list of checks

dump is W x H PEs (order y x n) of two passes of N words each, laid out as
layout.csv says. registers.csv gets one row per word: what pass one read on
PE (0, 0), how many distinct values the PEs read, whether the value follows
x or y, and on how many PEs it changed between the passes. checks.csv holds
what the map claims and the run can confirm; exit status 1 if any failed
"""
import argparse
import csv
import sys

import numpy as np

TIMER = 0x7b30  # the timer address every cerebench kernel already uses


def load_layout(path):
    with open(path, newline="") as f:
        rows = list(csv.DictReader(f))
    words = []
    for r in rows:
        start, n = int(r["start"], 16), int(r["words"])
        for j in range(n):
            label = r["name"] if n == 1 else f"{r['name']}[{j}]"
            words.append((start + j, label, r["name"], int(r["offset"]) + j))
    return rows, words


def pattern(v, xs, ys):
    """how a W x H plane of 16-bit words relates to the PE coordinates"""
    if (v == v[0, 0]).all():
        return "same", int(v[0, 0])
    for name, grid in (("x", xs), ("y", ys)):
        d = (v.astype(np.int64) - grid) % 65536
        if (d == d[0, 0]).all():
            return f"{name}+c", int(d[0, 0])
    return "per-pe", None


def tsc48(plane, base):
    w = [plane[:, :, base + i].astype(np.int64) for i in range(3)]
    return w[0] | (w[1] << 16) | (w[2] << 32)


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--w", type=int, required=True)
    p.add_argument("--h", type=int, required=True)
    p.add_argument("--layout", default="layout.csv")
    p.add_argument("--dump", required=True)
    p.add_argument("--done", required=True)
    p.add_argument("--registers", default="registers.csv")
    p.add_argument("--checks", default="checks.csv")
    args = p.parse_args()

    ranges, words = load_layout(args.layout)
    n = len(words)
    raw = np.fromfile(args.dump, dtype=np.uint16)
    if raw.size != args.w * args.h * 2 * n:
        sys.exit(f"{args.dump}: expected {args.w * args.h * 2 * n} words, got {raw.size}")
    dump = raw.reshape(args.h, args.w, 2 * n)
    done = np.fromfile(args.done, dtype=np.uint16).reshape(args.h, args.w)
    ys, xs = np.mgrid[0:args.h, 0:args.w]

    kinds = {}
    with open(args.registers, "w", newline="") as f:
        out = csv.writer(f)
        out.writerow(["addr", "register", "pe00_first", "pe00_second", "distinct_pes",
                      "pattern", "offset_c", "changed_pes"])
        for addr, label, _name, off in words:
            a, b = dump[:, :, off], dump[:, :, n + off]
            kind, c = pattern(a, xs, ys)
            changed = int((a != b).sum())
            kinds[kind] = kinds.get(kind, 0) + 1
            kinds["changed"] = kinds.get("changed", 0) + (changed > 0)
            out.writerow([f"{addr:#06x}", label, f"{a[0, 0]:#06x}", f"{b[0, 0]:#06x}",
                          len(np.unique(a)), kind, "" if c is None else c, changed])

    checks = []

    def check(name, ok, detail):
        checks.append((name, "skip" if ok is None else "pass" if ok else "fail", detail))

    check("every PE finished", bool((done == 1).all()),
          f"{int((done == 1).sum())} of {done.size} PEs set done")

    by_name = {r["name"]: r for r in ranges}
    tsc = by_name.get("TSC")
    check("map puts TSC at the known timer address",
          None if tsc is None else int(tsc["start"], 16) == TIMER,
          "TSC not probed" if tsc is None else f"TSC starts at {tsc['start']}")
    if tsc is None:
        check("TSC moves between the passes", None, "TSC not probed")
    else:
        t0 = tsc48(dump, int(tsc["offset"]))
        t1 = tsc48(dump, n + int(tsc["offset"]))
        delta = t1 - t0
        moved = bool((delta != 0).all())
        way = "up" if (delta > 0).all() else "down" if (delta < 0).all() else "mixed"
        check("TSC moves between the passes", moved,
              f"counts {way}; |delta| {int(abs(delta).min())}..{int(abs(delta).max())} cycles")

    for reg, axis, grid in (("FAB_COL_ID", "x", xs), ("FAB_ROW_ID", "y", ys)):
        r = by_name.get(reg)
        if r is None:
            check(f"{reg} steps one per PE in {axis}", None, f"{reg} not probed")
            continue
        v = dump[:, :, int(r["offset"])]
        kind, c = pattern(v, xs, ys)
        check(f"{reg} steps one per PE in {axis}", kind == f"{axis}+c",
              f"reads {axis} + {c}" if kind == f"{axis}+c" else
              f"reads {kind}, PE (0,0) = {int(v[0, 0])}")

    with open(args.checks, "w", newline="") as f:
        out = csv.writer(f)
        out.writerow(["check", "status", "detail"])
        out.writerows(checks)

    for name, status, detail in checks:
        print(f"  {status:4}  {name}: {detail}")
    passed = sum(s == "pass" for _, s, _ in checks)
    failed = sum(s == "fail" for _, s, _ in checks)
    print(f"address-map words={n} same={kinds.get('same', 0)} follows_x={kinds.get('x+c', 0)} "
          f"follows_y={kinds.get('y+c', 0)} per_pe={kinds.get('per-pe', 0)} "
          f"changed={kinds.get('changed', 0)}")
    print(f"address-map checks passed={passed} failed={failed}")
    sys.exit(1 if failed else 0)


if __name__ == "__main__":
    main()
