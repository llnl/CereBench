"""cerebench command line

    cerebench list
    cerebench info compute-burn
    cerebench doctor
    cerebench run compute-burn --target sim --size quick
    cerebench run cg-dotprod --target hw -p VARIANT=two_phase -p K=2 -p B=1
    cerebench sweep cg-dotprod --target sim -p VARIANT=chain,two_phase -p K=1,2,4 -p B=1
    cerebench report

--target picks the simulator (sim) or the wafer (hw); everything else about
the machine comes from its site file in sites/.
"""

import argparse
import csv
import itertools
import json
import sys
from pathlib import Path

from . import __version__
from .bench import load_benchmarks
from .doctor import doctor
from .paths import find_root, work_root
from .runner import Run
from .sites import detect, inside, load_sites, reexec


def _overrides(pairs, allow_lists):
    out = {}
    for pair in pairs or []:
        if "=" not in pair:
            raise SystemExit(f"cerebench: -p wants KEY=VALUE, got {pair!r}")
        key, value = pair.split("=", 1)
        values = value.split(",") if allow_lists else [value]
        if len(values) > 1 and not allow_lists:
            raise SystemExit("cerebench: comma lists are for `cerebench sweep`")
        out[key.strip()] = [v.strip() for v in values]
    return out


def _bench(benchmarks, name):
    if name not in benchmarks:
        raise SystemExit(f"cerebench: no benchmark {name!r}; see `cerebench list`")
    return benchmarks[name]


def cmd_list(args, root, sites):
    benchmarks = load_benchmarks(root)
    print(f"{'benchmark':22s} {'layer':11s} {'targets':8s} summary")
    for b in benchmarks.values():
        print(f"{b.name:22s} {b.layer:11s} {','.join(b.targets()):8s} {b.summary}")
    print(f"\nsites: {', '.join(f'{s.name} ({s.default_target})' for s in sites.values())}")
    return 0


def cmd_info(args, root, sites):
    b = _bench(load_benchmarks(root), args.benchmark)
    print(f"{b.name}: {b.summary}  [{b.layer}]  ({b.path})")
    for key, value in b.spec.items():
        print(f"  {key}: {value}")
    print(f"  parameters: {', '.join(f'{k}={v}' for k, v in b.data.get('params', {}).items())}")
    for key, value in b.data.get("derived", {}).items():
        print(f"  derived {key} = {value}")
    for size, preset in b.data.get("sizes", {}).items():
        flat = {k: v for k, v in preset.items() if not isinstance(v, dict)}
        print(f"  size {size}: {flat}" + "".join(
            f"  {t}: {v}" for t, v in preset.items() if isinstance(v, dict)))
    for target in b.targets():
        recipe = b.target(target)
        print(f"  {target}:")
        for step in recipe.get("build", []):
            print(f"    build  {step}")
        if recipe.get("queue"):
            print(f"    queue  {recipe['queue']}")
        for step in recipe.get("steps", []):
            print(f"    step   {step}")
    return 0


def cmd_doctor(args, root, sites):
    return doctor(detect(sites, args.site), root)


def _configs(bench, target, size, lists):
    keys = list(lists)
    configs = []
    for combo in itertools.product(*(lists[k] for k in keys)):
        configs.append(bench.resolve(target, size, dict(zip(keys, combo))))
    return configs


def cmd_run(args, root, sites, sweep=False):
    site = detect(sites, args.site)
    target = args.target or site.default_target
    if not site.available(target):
        raise SystemExit(f"cerebench: site {site.name} can't run {target}. "
                         f"{site.target(target).get('note', '')}".rstrip())
    bench = _bench(load_benchmarks(root), args.benchmark)
    bench.target(target)
    lists = _overrides(args.param, allow_lists=sweep)
    configs = _configs(bench, target, args.size, lists)
    args.overrides = {k: v if sweep else v[0] for k, v in lists.items()}
    return Run(root, work_root(root), site, bench, target, args).run(configs)


def cmd_report(args, root, sites):
    workroot = work_root(root)
    dirs = [Path(d) for d in args.dirs] or sorted(
        p for p in (workroot / "results").iterdir()
        if (p / "run.json").is_file() and (p / "summary.csv").is_file())
    rows, fields = [], ["run", "benchmark", "target", "site", "started"]
    for d in dirs:
        meta = json.loads((d / "run.json").read_text())
        with (d / "summary.csv").open(newline="") as f:
            for row in csv.DictReader(f):
                full = {"run": d.name, "benchmark": meta["benchmark"],
                        "target": meta["target"], "site": meta["site"],
                        "started": meta["started"], **row}
                rows.append(full)
                fields += [k for k in row if k not in fields]
    out = Path(args.output) if args.output else workroot / "results" / "all-results.csv"
    with out.open("w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)
    print(f"{len(rows)} rows from {len(dirs)} run(s) -> {out}")
    return 0


def parser():
    p = argparse.ArgumentParser(prog="cerebench", description=__doc__,
                                formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--version", action="version", version=f"cerebench {__version__}")
    p.add_argument("--site", help="site name from sites/ (default: from the hostname)")
    sub = p.add_subparsers(dest="command", required=True)

    sub.add_parser("list", help="benchmarks and sites")
    info = sub.add_parser("info", help="spec, parameters and steps of one benchmark")
    info.add_argument("benchmark")
    sub.add_parser("doctor", help="check this machine's tools and wafer server")

    for name, helptext in (("run", "one configuration"),
                           ("sweep", "every combination of comma-listed -p values")):
        r = sub.add_parser(name, help=helptext)
        r.add_argument("benchmark")
        r.add_argument("--target", choices=("sim", "hw"),
                       help="sim or hw (default: the site's default_target)")
        r.add_argument("--size", help="size preset from the benchmark file, e.g. quick, full")
        r.add_argument("-p", "--param", action="append", metavar="KEY=VALUE",
                       help="set a parameter" + (", comma lists sweep" if name == "sweep" else ""))
        r.add_argument("--runs", type=int, default=5, help="hardware timing runs per configuration")
        r.add_argument("--job", help="use this existing wafer job (kept afterwards)")
        r.add_argument("--keep-job", action="store_true", help="don't cancel the wafer job at the end")
        r.add_argument("--results-dir", help="write here; re-using one resumes a sweep")
        r.add_argument("--keep-build", action="store_true", help="keep build directories")
        r.add_argument("--keep-going", action="store_true", help="continue after a failed configuration")
        r.add_argument("--min-free-gb", type=float, default=5.0)
        r.add_argument("--dry-run", action="store_true", help="print the steps, run nothing")

    rep = sub.add_parser("report", help="merge every results/*/summary.csv into one CSV")
    rep.add_argument("dirs", nargs="*")
    rep.add_argument("-o", "--output")
    return p


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    args = parser().parse_args(argv)
    root = find_root()
    sites = load_sites(root)
    # commands that call the toolchain run inside the site's environment
    if args.command in ("run", "sweep", "doctor") and not getattr(args, "dry_run", False):
        site = detect(sites, args.site)
        if site.enter_template and not inside(site):
            reexec(site, root, argv)
    handler = {
        "list": cmd_list, "info": cmd_info, "doctor": cmd_doctor,
        "run": cmd_run, "report": cmd_report,
        "sweep": lambda a, r, s: cmd_run(a, r, s, sweep=True),
    }[args.command]
    sys.exit(handler(args, root, sites))
