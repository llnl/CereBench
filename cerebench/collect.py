"""turn a benchmark's own output into one flat row of numbers

Three shapes cover everything so far:
  keyed   one row per metric (cg-dotprod's metric,cycles; the burns'
          duration,mean_cycles,...); columns become <key> or <key>_<column>
  trials  one row per hardware run (run_5_timings.sh); numeric columns
          become <column>_mean/_std/_min/_max plus trials
  regex   numbers pulled out of the run log (the reference CG)
"""

import csv
import re
import statistics


def _float(text):
    try:
        return float(text)
    except (TypeError, ValueError):
        return None


def _keyed(rows, spec):
    key = spec["key"]
    values = spec.get("values")
    out = {}
    for row in rows:
        columns = values or [c for c in row if c != key and _float(row[c]) is not None]
        for column in columns:
            name = row[key] if len(columns) == 1 else f"{row[key]}_{column}"
            out[name] = row.get(column, "")
    return out


def _trials(rows, spec):
    columns = spec.get("values") or [
        c for c in rows[0] if c not in ("trial", "run") and _float(rows[0][c]) is not None]
    out = {"trials": len(rows)}
    for column in columns:
        nums = [v for v in (_float(r.get(column)) for r in rows) if v is not None]
        if not nums:
            continue
        out[f"{column}_mean"] = f"{statistics.mean(nums):.3f}"
        out[f"{column}_std"] = f"{statistics.pstdev(nums):.3f}"
        out[f"{column}_min"] = f"{min(nums):g}"
        out[f"{column}_max"] = f"{max(nums):g}"
    return out


def _regex(text, spec):
    out = {}
    for name, pattern in spec["patterns"].items():
        found = re.findall(pattern, text, re.MULTILINE)
        if found:
            out[name] = found[-1]
    return out


def summarize(spec, workdir, log_text):
    if not spec:
        return {}
    kind = spec.get("format", "keyed")
    if kind == "regex":
        return _regex(log_text, spec)
    path = workdir / spec["file"]
    if not path.is_file():
        return {}
    with path.open(newline="") as f:
        rows = [r for r in csv.DictReader(f) if r]
    if not rows:
        return {}
    return _trials(rows, spec) if kind == "trials" else _keyed(rows, spec)
