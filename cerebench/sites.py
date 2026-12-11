"""machine profiles: where the toolchain is and how to reach the wafer

A site file says how to enter the toolchain environment (the nix flake here,
the Environment/ scripts on kingfisher), which targets the machine can run,
and the make variables and wafer server each target needs. cerebench picks
the site from $CEREBENCH_SITE or the hostname and, for commands that need
the tools, re-runs itself inside that environment once.
"""

import fnmatch
import os
import shlex
import shutil
import socket
import subprocess
import sys
import tomllib
from pathlib import Path

from .paths import PACKAGE_DIR

TARGETS = ("sim", "hw")
ACTIVE_VAR = "CEREBENCH_SITE_ACTIVE"


class Site:
    def __init__(self, path, data):
        self.path = path
        self.data = data
        self.name = data.get("name", path.stem)
        self.description = data.get("description", "")
        self.hostnames = data.get("hostnames", [])
        self.enter_template = data.get("enter", "")
        self.default_target = data.get("default_target", "sim")

    def target(self, name):
        """settings for one target; available unless the file says otherwise"""
        table = dict(self.data.get(name, {}))
        table.setdefault("available", True)
        table.setdefault("make_vars", {})
        return table

    def available(self, name):
        return self.target(name)["available"]

    def matches(self, hostname):
        return any(fnmatch.fnmatch(hostname, pattern) for pattern in self.hostnames)


def load_sites(root):
    files = sorted((root / "sites").glob("*.toml"))
    # personal copies win over the shipped ones with the same name
    user_dir = Path(os.environ.get("XDG_CONFIG_HOME", "~/.config")).expanduser() / "cerebench" / "sites"
    files += sorted(user_dir.glob("*.toml"))
    sites = {}
    for path in files:
        with path.open("rb") as f:
            site = Site(path, tomllib.load(f))
        sites[site.name] = site
    return sites


def detect(sites, wanted=None):
    wanted = wanted or os.environ.get("CEREBENCH_SITE")
    if wanted:
        if wanted not in sites:
            raise SystemExit(f"cerebench: unknown site {wanted!r}; known: {', '.join(sites)}")
        return sites[wanted]
    hostname = socket.gethostname()
    for site in sites.values():
        if site.matches(hostname):
            return site
    raise SystemExit(
        f"cerebench: no site matches host {hostname!r}; pass --site or set "
        f"CEREBENCH_SITE (known: {', '.join(sites)}), or add the hostname "
        "to a file in sites/")


def inside(site):
    """already running inside this site's toolchain environment?"""
    if os.environ.get(ACTIVE_VAR) == site.name:
        return True
    # entered by hand (nix shell, sourced the scripts): the tools are on PATH
    return shutil.which("paint") is not None


def reexec(site, root, argv):
    """run this same cerebench command again inside the site's environment"""
    inner = " ".join([
        f"cd {shlex.quote(os.getcwd())} &&",
        f"{ACTIVE_VAR}={shlex.quote(site.name)}",
        f"CEREBENCH_ROOT={shlex.quote(str(root))}",
        f"PYTHONPATH={shlex.quote(str(PACKAGE_DIR.parent))}${{PYTHONPATH:+:$PYTHONPATH}}",
        "python3 -m cerebench",
        *map(shlex.quote, argv),
    ])
    outer = site.enter_template.format(command=shlex.quote(inner))
    print(f"cerebench: entering the {site.name} environment", file=sys.stderr, flush=True)
    sys.exit(subprocess.run(["bash", "-c", outer]).returncode)
