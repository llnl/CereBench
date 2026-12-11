"""where the benchmark sources live and where builds and results go"""

import os
import sys
from pathlib import Path

PACKAGE_DIR = Path(__file__).resolve().parent


def _is_root(path):
    return all((path / name).is_dir() for name in ("benchmarks", "sites", "src"))


def find_root():
    """the directory holding benchmarks/, sites/ and src/

    checked in order: $CEREBENCH_ROOT, the current directory and its
    parents, the checkout this package sits in, and <prefix>/share/cerebench
    for an installed copy (spack puts the sources there)
    """
    candidates = []
    if os.environ.get("CEREBENCH_ROOT"):
        candidates.append(Path(os.environ["CEREBENCH_ROOT"]).expanduser())
    cwd = Path.cwd()
    candidates += [cwd, *cwd.parents]
    candidates.append(PACKAGE_DIR.parent)
    candidates.append(Path(sys.prefix) / "share" / "cerebench")
    for path in candidates:
        if _is_root(path):
            return path.resolve()
    raise SystemExit(
        "cerebench: can't find the benchmark sources (benchmarks/, sites/, "
        "src/); run inside the checkout or set CEREBENCH_ROOT")


def work_root(root):
    """builds and results go next to the sources when that's writable,
    otherwise under $CEREBENCH_WORK or ./cerebench-work"""
    if os.environ.get("CEREBENCH_WORK"):
        path = Path(os.environ["CEREBENCH_WORK"]).expanduser()
    elif os.access(root, os.W_OK):
        path = root
    else:
        path = Path.cwd() / "cerebench-work"
    path.mkdir(parents=True, exist_ok=True)
    return path.resolve()
