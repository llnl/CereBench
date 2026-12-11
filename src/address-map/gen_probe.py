#!/usr/bin/env python3
"""write probe.w: a kernel that reads a set of config address ranges twice

the ranges come from sdr-addr-map.txt (the decoded SDR config address map).
Sets:
  safe   the registers already read on the simulator without trouble:
         timer, perf-counter block, power block, fabric row/col id
  named  every named range except MAIN_MEM
  all    named plus the unnamed ('?') ranges
named and all leave out SIM_UNREADABLE, the ranges simfabric refuses to read.
EXCLUDE drops more ranges by name or start address (e.g. "DCACHE 0x7800");
ONLY probes just the ranges it names, whatever the set or SIM_UNREADABLE
(scan_ranges.py uses it to try one range at a time).
Also writes layout.csv (where each range sits in dump[]) and probe-words.txt
(words per pass)
"""
import argparse
import csv
from pathlib import Path

SAFE = {
    "TSC", "PERF_CNTR0", "PERF_CNTR1", "PERF_CNT0_CFG", "PERF_CNT1_CFG",
    "PERF_CNT_CTRL", "PERF_CNT_FILTER", "FAB_ROW_ID", "FAB_COL_ID",
    "MSTR_PWR_CTRL", "PWR_CHIP_CTRL", "PWR_REFILL_BOUND", "PWR_DIDT_POS_DELTA",
    "PWR_DIDT_NEG_DELTA", "PWR_CHIP_DELTA", "PWR_MAX_CREDS", "PWR_PULSEGEN",
    "SDR_PWR_WEIGHTS", "PWR_REFILL_SNAPSHOT", "PWR_REFILL_RATE",
    "PWR_DRPY_ROUTE", "PWR_STATUS",
}
# ranges simfabric stops on when read as an operand (make scan SET=all,
# SDK 2.10.0): the descriptor registers say "Reading CFG[7d40] (XDSR) not
# allowed for SRC1", the two unnamed words hit an assertion in read_exsrc
SIM_UNREADABLE = {"xdsr", "str", "src0_dsr", "src1_dsr", "dst_dsr", "0x72fe", "0x72ff"}
# the timer control word every cerebench kernel writes to start the TSC
TIMER_CONTROL = 0x7b34


def load_map(path):
    ranges = []
    for line in Path(path).read_text().splitlines():
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        type_id, end, start, _pad, name = line.split()
        ranges.append({"type_id": int(type_id), "start": int(start, 16),
                       "end": int(end, 16), "name": name})
    return ranges


def matches(r, keys):
    return r["name"].lower() in keys or f"{r['start']:#06x}" in keys


def select(ranges, which, exclude, only=(), skip_unreadable=True):
    drop = {e.lower() for e in exclude}
    keep = {o.lower() for o in only}
    out = []
    for r in ranges:
        if r["name"] == "MAIN_MEM" or matches(r, drop):
            continue
        if keep:
            if not matches(r, keep):
                continue
        elif skip_unreadable and matches(r, SIM_UNREADABLE):
            continue
        elif which == "safe" and r["name"] not in SAFE:
            continue
        elif which == "named" and r["name"] == "?":
            continue
        out.append(r)
    out.sort(key=lambda r: r["start"])
    for a, b in zip(out, out[1:]):
        if b["start"] <= a["end"]:
            raise SystemExit(f"map ranges overlap: {a} {b}")
    return out


def kernel(ranges, which, words):
    decls, reads = [], []
    for r in ranges:
        n = r["end"] - r["start"] + 1
        r["sym"] = f"m{r['start']:04x}"
        decls.append(f"xp {r['sym']}[{n}] address({r['start']:#06x});"
                     f"  // {r['name']}")
    ctrl = next((r for r in ranges if r["start"] <= TIMER_CONTROL <= r["end"]), None)
    if ctrl:
        start_timer = f"{ctrl['sym']}[{TIMER_CONTROL - ctrl['start']}] <- 4;"
    else:
        decls.append(f"xp timercontrolreg[1] address({TIMER_CONTROL:#06x});")
        start_timer = "timercontrolreg[0] <- 4;"

    def one_pass(base):
        lines = []
        for r in ranges:
            n = r["end"] - r["start"] + 1
            off = base + r["offset"]
            if n == 1:
                lines.append(f"    dump[{off}] <- {r['sym']}[0];")
            else:
                lines.append(f"    k in [0, {n}) dump[{off} + k] <- {r['sym']}[k];")
        return lines

    return "\n".join([
        f"// probe.w -- written by gen_probe.py from sdr-addr-map.txt (set {which}),",
        "// don't edit by hand",
        "//",
        "// every PE reads the selected config ranges into dump[], spins SPIN",
        "// iterations and reads them again; the host compares the two passes",
        "// and the PEs. The only write is starting the timer",
        "",
        "xp param SPIN;",
        "",
        *decls,
        "",
        f"xp dump[n={2 * words}];",
        "xp done[n=1];",
        "",
        "{",
        "    xp k;",
        "    xp s;",
        "",
        "    done[0] <- 0;",
        f"    {start_timer}",
        "",
        "    // first pass",
        *one_pass(0),
        "",
        "    s in [0, SPIN) { }",
        "",
        "    // second pass",
        *one_pass(words),
        "",
        "    done[0] <- 1;",
        "}",
        "",
    ])


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--map", default="sdr-addr-map.txt")
    p.add_argument("--set", dest="which", choices=["safe", "named", "all"], default="safe")
    p.add_argument("--exclude", default="", help="names or start addresses, space or comma separated")
    p.add_argument("--only", default="", help="probe just these names or start addresses")
    p.add_argument("--kernel", default="probe.w")
    p.add_argument("--layout", default="layout.csv")
    p.add_argument("--words", default="probe-words.txt")
    args = p.parse_args()

    split = lambda text: text.replace(",", " ").split()
    ranges = select(load_map(args.map), args.which, split(args.exclude), split(args.only))
    words = 0
    for r in ranges:
        r["offset"] = words
        words += r["end"] - r["start"] + 1
    if not ranges:
        raise SystemExit("nothing left to probe")

    Path(args.kernel).write_text(kernel(ranges, args.which, words))
    with open(args.layout, "w", newline="") as f:
        out = csv.writer(f)
        out.writerow(["offset", "words", "start", "end", "name", "type_id"])
        for r in ranges:
            out.writerow([r["offset"], r["end"] - r["start"] + 1, f"{r['start']:#06x}",
                          f"{r['end']:#06x}", r["name"], r["type_id"]])
    Path(args.words).write_text(f"{words}\n")
    print(f"{args.kernel}: {len(ranges)} ranges, {words} words per pass (set {args.which})")


if __name__ == "__main__":
    main()
