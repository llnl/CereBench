#!/usr/bin/env python3
"""try every range of a set on its own: can the simulator read it?

for each range, builds a probe of just that range on a 2x2 grid in scan/
(symlinks to the files here, so the Makefile still finds ../common) and runs
it. The result per range is ok, or the simulator's FATAL location, e.g. an
assertion in read_exsrc, or its message when it gives one. Writes
ranges-sim.csv
"""
import argparse
import csv
import os
import re
import subprocess
import time
from pathlib import Path

import gen_probe

FILES = ["Makefile", "bench.paint", "gen_probe.py", "report.py", "sdr-addr-map.txt"]


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--set", dest="which", choices=["safe", "named", "all"], default="all")
    p.add_argument("--map", default="sdr-addr-map.txt")
    p.add_argument("--out", default="ranges-sim.csv")
    p.add_argument("--cycles", default="20000")
    args = p.parse_args()

    here = Path.cwd()
    scan = here / "scan"
    scan.mkdir(exist_ok=True)
    for f in FILES:
        link = scan / f
        if not link.is_symlink():
            link.symlink_to(here / f)

    # every range of the set, the known-unreadable ones too, so they get re-tested
    ranges = gen_probe.select(gen_probe.load_map(args.map), args.which, [], skip_unreadable=False)
    # keep the caller's make variables (CONTAINER_BIN, ...) out of the way
    # of the ones set here
    env = {k: v for k, v in os.environ.items() if k not in ("MAKEFLAGS", "MFLAGS", "MAKELEVEL")}
    rows = []
    for i, r in enumerate(ranges, 1):
        start = f"{r['start']:#06x}"
        t = time.time()
        cmd = ["make", "--no-print-directory", "test/sim", "W=2", "H=2", "SET=all",
               f"ONLY={start}", f"SIM_CYCLES={args.cycles}",
               f"CONTAINER_BIN={os.environ.get('CONTAINER_BIN', '')}"]
        run = subprocess.run(cmd, cwd=scan, env=env, capture_output=True, text=True)
        log = scan / "address-map-sim.log"
        text = log.read_text(errors="replace") if log.is_file() else ""
        why = re.findall(r"FATAL: .*Msg: (.*)", text)
        where = re.findall(r"FATAL: Location: (\S+ \(\S+\))", text)
        if run.returncode == 0:
            status, detail = "ok", ""
        elif why or where:
            status, detail = "sim-fatal", (why or where)[0].strip()
        else:
            status, detail = "failed", (run.stdout + run.stderr).strip().splitlines()[-1:]
            detail = detail[0] if detail else f"rc {run.returncode}"
        rows.append([start, f"{r['end']:#06x}", r["end"] - r["start"] + 1, r["name"], status, detail])
        print(f"[{i}/{len(ranges)}] {start} {r['name']:22} {status} {detail} "
              f"({time.time() - t:.1f}s)", flush=True)

    with open(args.out, "w", newline="") as f:
        out = csv.writer(f)
        out.writerow(["start", "end", "words", "name", "status", "detail"])
        out.writerows(rows)
    ok = sum(r[4] == "ok" for r in rows)
    print(f"address-map scan readable={ok} unreadable={len(rows) - ok} of {len(rows)}")


if __name__ == "__main__":
    main()
