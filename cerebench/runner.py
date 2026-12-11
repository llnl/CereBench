"""build, run and collect one or more configurations of a benchmark

Every configuration gets a fresh build directory (deleted afterwards unless
asked to keep it), its steps run in order with all output in one log, the
files it is meant to keep are copied into the results directory, and one
row goes into summary.csv. On hardware a single wafer job serves the whole
run and is cancelled at the end if cerebench created it.
"""

import csv
import json
import os
import platform
import shutil
import socket
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path

from . import __version__
from .collect import summarize

TOOLS = ("paint", "milink", "weight", "miset", "mielf", "simfabric",
         "elfmi", "miget", "csclient")


class Missing(dict):
    def __missing__(self, key):
        raise SystemExit(f"cerebench: step uses {{{key}}} but no parameter "
                         f"or setting has that name")


def _free_gb(path):
    return shutil.disk_usage(path).free / 2**30


def _size_mb(path):
    return sum(p.stat().st_size for p in path.rglob("*") if p.is_file()) / 2**20


def _read_summary(path):
    if not path.is_file():
        return []
    with path.open(newline="") as f:
        return list(csv.DictReader(f))


def _write_summary(path, rows, first_fields):
    fields = list(first_fields)
    for row in rows:
        for key in row:
            if key not in fields:
                fields.append(key)
    if "note" in fields:
        fields.remove("note")
        fields.append("note")
    with path.open("w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=fields)
        writer.writeheader()
        for row in rows:
            writer.writerow({k: row.get(k, "") for k in fields})


def _copy_outputs(patterns, workdir, dest):
    for pattern in patterns:
        for src in workdir.glob(pattern):
            target = dest / src.relative_to(workdir)
            target.parent.mkdir(parents=True, exist_ok=True)
            if src.is_dir():
                shutil.copytree(src, target, dirs_exist_ok=True)
            else:
                shutil.copy2(src, target)


def _stage(bench, params, work):
    """fresh build dir; returns the directory the steps run in"""
    shutil.rmtree(work, ignore_errors=True)
    source = bench.source_dir(params)
    if bench.stage_mode() == "in-place":
        work.mkdir(parents=True)
        return source
    shutil.copytree(source, work, symlinks=True,
                    ignore=shutil.ignore_patterns("__pycache__", "*.pyc"))
    return work


class Run:
    def __init__(self, root, workroot, site, bench, target, opts):
        self.root = root
        self.site = site
        self.bench = bench
        self.target = target
        self.opts = opts
        self.settings = site.target(target)
        self.recipe = bench.target(target)
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        self.stamp = stamp
        self.results = Path(opts.results_dir) if opts.results_dir else (
            workroot / "results" / f"{stamp}_{bench.name}_{target}")
        self.build_root = workroot / "build" / "cerebench" / f"{stamp}_{bench.name}_{target}"
        self.job = opts.job or f"cerebench-{bench.name}-{stamp}"
        self.own_job = opts.job is None
        self.job_used = False
        self.queued = False
        self.env = dict(os.environ)
        self.env["CEREBENCH_COMMON"] = str(root / "src" / "common")
        self.env.update({k: str(v) for k, v in self.settings.get("env", {}).items()})

    # ------------------------------------------------------------ helpers
    def fields(self, params, work):
        fields = Missing(params)
        fields.update(
            make_vars=self.bench.make_vars(params, self.settings["make_vars"]),
            work=str(work),
            out=str(work / "hardware_runs"),
            job=self.job,
            server=self.settings.get("server", ""),
            lifetime=self.settings.get("lifetime", 1000),
            runs=self.opts.runs,
        )
        return fields

    def steps(self, params, work):
        fields = self.fields(params, work)
        steps = [s.format_map(fields) for s in self.recipe.get("build", [])]
        queue = self.recipe.get("queue")
        if queue and not self.queued:
            steps.append(queue.format_map(fields))
        steps += [s.format_map(fields) for s in self.recipe.get("steps", [])]
        return steps

    def meta(self, configs, status):
        return {
            "cerebench": __version__,
            "benchmark": self.bench.name,
            "target": self.target,
            "site": self.site.name,
            "host": socket.gethostname(),
            "python": platform.python_version(),
            "started": self.stamp,
            "status": status,
            "size": self.opts.size,
            "overrides": self.opts.overrides,
            "configurations": len(configs),
            "job": self.job if self.target == "hw" else None,
            "server": self.settings.get("server") if self.target == "hw" else None,
            "make_vars_from_site": self.settings["make_vars"],
            "tools": {t: shutil.which(t) for t in TOOLS},
            "spec": self.bench.spec,
        }

    def teardown(self):
        if self.target != "hw" or not self.job_used or not self.own_job or self.opts.keep_job:
            return
        print(f"cancelling wafer job {self.job}", flush=True)
        subprocess.run(
            ["csclient", "bundle", "-bn", self.job, "--cancel"],
            env={**self.env, "CSRTSERV": self.settings.get("server", "")})

    # ------------------------------------------------------------ one config
    def run_one(self, params, tag):
        bench = self.bench
        row = {"tag": tag, **params}
        reason = bench.skip_reason(params)
        if reason:
            row.update(status="skipped", note=reason)
            return row
        if _free_gb(self.build_root.parent) < self.opts.min_free_gb:
            raise SystemExit(f"cerebench: less than {self.opts.min_free_gb} GB "
                             f"free for builds; stopping before {tag}")
        work = self.build_root / tag
        cwd = _stage(bench, params, work)
        keep = self.results / "configs" / tag
        keep.mkdir(parents=True, exist_ok=True)
        log_path = keep / "cerebench.log"
        t0 = time.time()
        status = "ok"
        with log_path.open("w") as log:
            for i, step in enumerate(self.steps(params, work), 1):
                log.write(f"\n$ {step}\n")
                log.flush()
                if self.target == "hw":
                    self.job_used = True
                rc = subprocess.run(["bash", "-c", step], cwd=cwd, env=self.env,
                                    stdout=log, stderr=subprocess.STDOUT).returncode
                if rc != 0:
                    status = f"failed step {i} rc {rc}"
                    break
        if status == "ok" and self.recipe.get("queue"):
            self.queued = True
        row["seconds"] = f"{time.time() - t0:.1f}"
        row["scratch_mb"] = f"{_size_mb(work):.1f}"
        log_text = log_path.read_text(errors="replace")
        _copy_outputs(self.recipe.get("outputs", []), work, keep)
        row.update(summarize(self.recipe.get("summary"), work, log_text))
        if status != "ok":
            row["note"] = " | ".join(log_text.strip().splitlines()[-3:])[:300]
        row["status"] = status
        if not self.opts.keep_build:
            shutil.rmtree(work, ignore_errors=True)
        return row

    # ------------------------------------------------------------ all configs
    def run(self, configs):
        tags = []
        for params in configs:
            tag = self.bench.tag(params)
            while tag in tags:
                tag += "+"
            tags.append(tag)

        if self.opts.dry_run:
            for params, tag in zip(configs, tags):
                work = self.build_root / tag
                cwd = work if self.bench.stage_mode() == "copy" else self.bench.source_dir(params)
                print(f"== {tag}  (in {cwd})")
                reason = self.bench.skip_reason(params)
                if reason:
                    print(f"   skipped: {reason}")
                    continue
                for step in self.steps(params, work):
                    print(f"   $ {step}")
                if self.recipe.get("queue"):
                    self.queued = True
            return None

        self.results.mkdir(parents=True, exist_ok=True)
        self.build_root.mkdir(parents=True, exist_ok=True)
        summary = self.results / "summary.csv"
        rows = _read_summary(summary)
        done = {r["tag"] for r in rows if r.get("status") in ("ok", "skipped")}
        first = ["tag", "status", "seconds", "scratch_mb", *configs[0]]
        (self.results / "run.json").write_text(json.dumps(self.meta(configs, "running"), indent=2))
        print(f"{self.bench.name} on {self.target} ({self.site.name}): "
              f"{len(configs)} configuration(s) -> {self.results}", flush=True)
        failed = 0
        try:
            for i, (params, tag) in enumerate(zip(configs, tags), 1):
                if tag in done:
                    continue
                print(f"[{i}/{len(configs)}] {tag} ...", end=" ", flush=True)
                row = self.run_one(params, tag)
                rows = [r for r in rows if r["tag"] != tag] + [row]
                _write_summary(summary, rows, first)
                print(f"{row['status']} ({row.get('seconds', '-')} s)", flush=True)
                if row["status"].startswith("failed"):
                    failed += 1
                    print(f"    log: {self.results / 'configs' / tag / 'cerebench.log'}")
                    if not self.opts.keep_going:
                        break
        finally:
            self.teardown()
            status = "failed" if failed else "done"
            (self.results / "run.json").write_text(json.dumps(self.meta(configs, status), indent=2))
            if not self.opts.keep_build:
                shutil.rmtree(self.build_root, ignore_errors=True)
        print(f"summary: {summary}")
        return 1 if failed else 0
