"""benchmark descriptions: one benchmarks/<name>.toml per benchmark

Each file holds the written spec of the work, the parameters (defaults,
derived values and size presets) and, per target, the shell steps that
build, run and time it plus the files to keep and how to read the summary.
"""

import shlex
import tomllib

from .expr import evaluate
from .sites import TARGETS


def _number(value):
    """'16' -> 16, '0.5' -> 0.5, anything else stays a string"""
    if isinstance(value, str):
        for kind in (int, float):
            try:
                return kind(value)
            except ValueError:
                pass
    return value


class Benchmark:
    def __init__(self, root, path, data):
        self.root = root
        self.path = path
        self.data = data
        self.name = data.get("name", path.stem)
        self.layer = data.get("layer", "")
        self.summary = data.get("summary", "")
        self.spec = data.get("spec", {})
        self.internal = set(data.get("internal", []))

    # ------------------------------------------------------------ targets
    def targets(self):
        return [t for t in TARGETS if t in self.data]

    def target(self, name):
        if name not in self.data:
            raise SystemExit(f"cerebench: {self.name} has no {name} target "
                             f"(it has: {', '.join(self.targets()) or 'none'})")
        return self.data[name]

    # ------------------------------------------------------------ sources
    def source_dir(self, params):
        """src/<dir>; a [source] table can pick the dir from a parameter"""
        source = self.data.get("source", {})
        if "by" in source:
            key = params[source["by"]]
            choices = source["dirs"]
            if str(key) not in choices:
                raise SystemExit(f"cerebench: {self.name}: {source['by']}={key} "
                                 f"is not one of {', '.join(choices)}")
            return self.root / "src" / choices[str(key)]
        return self.root / "src" / source.get("dir", self.name)

    def stage_mode(self):
        # "copy": steps run in a fresh copy of the sources;
        # "in-place": steps run in the source dir and build into {work}
        return self.data.get("source", {}).get("stage", "copy")

    # ------------------------------------------------------------ params
    def sizes(self):
        return list(self.data.get("sizes", {}))

    def resolve(self, target, size=None, overrides=None):
        """defaults, then the size preset (and its per-target part), then
        command-line values; derived values fill in whatever is still unset
        by the preset or the command line"""
        params = {k: _number(v) for k, v in self.data.get("params", {}).items()}
        explicit = set()
        if size:
            preset = self.data.get("sizes", {}).get(size)
            if preset is None:
                raise SystemExit(f"cerebench: {self.name} has no size {size!r} "
                                 f"(sizes: {', '.join(self.sizes())})")
            for key, value in preset.items():
                if not isinstance(value, dict):
                    params[key] = _number(value)
                    explicit.add(key)
            for key, value in preset.get(target, {}).items():
                params[key] = _number(value)
                explicit.add(key)
        for key, value in (overrides or {}).items():
            params[key] = _number(value)
            explicit.add(key)
        derived = dict(self.data.get("derived", {}))
        derived.update(self.target(target).get("derived", {}))
        for key, text in derived.items():
            if key not in explicit:
                params[key] = evaluate(text, params)
        return params

    def skip_reason(self, params):
        for rule in self.data.get("skip", []):
            if evaluate(rule["if"], params):
                return rule.get("reason", rule["if"]).format(**params)
        return None

    def make_vars(self, params, site_vars):
        """K=V words for make: every non-internal parameter, then the site's
        variables for this target"""
        words = [f"{k}={shlex.quote(str(v))}" for k, v in params.items()
                 if k not in self.internal]
        words += [f"{k}={shlex.quote(str(v))}" for k, v in site_vars.items()]
        return " ".join(words)

    def tag(self, params):
        """directory-safe name for one configuration, from the swept keys"""
        keys = self.data.get("tag", list(params))
        # numbers keep their name (K16), words stand alone (two_phase)
        return "_".join(f"{k}{params[k]}" if isinstance(params[k], (int, float))
                        else str(params[k]) for k in keys if k in params)


def load_benchmarks(root):
    benchmarks = {}
    for path in sorted((root / "benchmarks").glob("*.toml")):
        with path.open("rb") as f:
            bench = Benchmark(root, path, tomllib.load(f))
        benchmarks[bench.name] = bench
    return benchmarks
