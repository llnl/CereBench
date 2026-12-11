"""check that this machine can run each target before spending wafer time"""

import importlib.util
import shutil
import socket
from urllib.parse import urlparse

SIM_TOOLS = ("make", "python3", "paint", "milink", "weight", "miset",
             "mielf", "elfmi", "miget")
HW_TOOLS = ("make", "python3", "paint", "milink", "weight", "miset",
            "mielf", "miget", "csclient", "unzip")


def _check_tools(names):
    missing = [t for t in names if shutil.which(t) is None]
    for t in names:
        print(f"    {'ok     ' if t not in missing else 'MISSING'} {t:10s} {shutil.which(t) or ''}")
    return not missing


def _reachable(url):
    parsed = urlparse(url)
    try:
        with socket.create_connection((parsed.hostname, parsed.port or 80), timeout=3):
            return True
    except OSError:
        return False


def doctor(site, root):
    print(f"site: {site.name} ({site.path})")
    print(f"sources: {root}")
    ok_all = True
    numpy = importlib.util.find_spec("numpy") is not None
    print(f"  python numpy: {'ok' if numpy else 'MISSING (input generators and verifiers need it)'}")
    ok_all &= numpy
    for target in ("sim", "hw"):
        settings = site.target(target)
        if not settings["available"]:
            print(f"  {target}: not available here. {settings.get('note', '')}".rstrip())
            continue
        print(f"  {target}:")
        tools = list(SIM_TOOLS if target == "sim" else HW_TOOLS)
        if target == "sim":
            container = settings["make_vars"].get("CONTAINER_BIN", "")
            tools.append(container or "simfabric")
        ok = _check_tools(tools)
        if target == "hw":
            server = settings.get("server", "")
            up = bool(server) and _reachable(server)
            print(f"    {'ok     ' if up else 'NO     '} wafer server {server or '(not set)'}")
            ok &= up
        ok_all &= ok
    print("ready" if ok_all else "not ready: fix the items above")
    return 0 if ok_all else 1
