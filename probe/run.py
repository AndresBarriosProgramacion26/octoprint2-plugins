"""Install one plugin next to a given OctoPrint and use that OctoPrint for a minute.

This executes third-party code. Run it only where there is nothing to steal:
in CI it runs in a job without secrets and with a read-only token.

    python -m probe.run --base VENV --plugin PATH_OR_URL [--out result.json]

VENV is a virtualenv with OctoPrint already installed. It is never modified:
the plugin goes to a throwaway overlay environment.
"""
import argparse
import http.client
import json
import os
import re
import shutil
import signal
import socket
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request
import zipfile
from pathlib import Path

APIKEY = "0" * 32
CONFIG = """\
server:
  firstRun: false
  onlineCheck: {enabled: false}
  pluginBlacklist: {enabled: false}
  pluginBlocklist: {enabled: false}
accessControl:
  autologinLocal: true
  autologinAs: admin
  localNetworks: [127.0.0.0/8]
plugins:
  virtual_printer: {enabled: true}
  tracking: {enabled: false, unique_id: null}
  errortracking: {enabled: false}
"""
GCODE = "M117 probe\nG28\nM104 S0\n;LAYER:0\nG1 X10 Y10 Z0.2 F3000\n;LAYER:1\nG1 X20 Y20 Z0.4 E1\n" + "G1 X10 Y10\nG1 X20 Y20\n" * 10 + "M105\n"
# the environment of the child is built from scratch, never inherited
KEEP = ("PATH", "LANG", "LC_ALL", "TMPDIR")
# pins that do nothing, the same on both versions
FAKE_PINS = {"PYTHONPATH": str(Path(__file__).resolve().parent / "stubs"), "GPIOZERO_PIN_FACTORY": "mock"}
# the last versions with everything that old setup.py files import
OLD_TOOLS = ["setuptools<66", "wheel<0.46"]


def clean_env(home, **extra):
    env = {k: os.environ[k] for k in KEEP if k in os.environ}
    env.update(HOME=str(home), PYTHONUNBUFFERED="1", PIP_DISABLE_PIP_VERSION_CHECK="1", **extra)
    return env


def run(cmd, home, timeout):
    """Run in its own process group; return (exit code or None on timeout, output)."""
    p = subprocess.Popen(cmd, env=clean_env(home), cwd=home, stdout=subprocess.PIPE,
                         stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL, start_new_session=True)
    try:
        out, _ = p.communicate(timeout=timeout)
        return p.returncode, out.decode("utf-8", "replace")
    except subprocess.TimeoutExpired:
        os.killpg(p.pid, signal.SIGKILL)
        out, _ = p.communicate()
        return None, out.decode("utf-8", "replace")


def site_packages(python):
    return subprocess.check_output(
        [python, "-c", "import sysconfig; print(sysconfig.get_path('purelib'))"], text=True).strip()


def make_overlay(base, where):
    """An empty venv that also sees the packages of `base`."""
    subprocess.check_call([f"{base}/bin/python", "-m", "venv", "--without-pip", str(where)])
    py = f"{where}/bin/python"
    Path(site_packages(py), "_base.pth").write_text(site_packages(f"{base}/bin/python") + "\n")
    return py


def has_pyproject(source):
    """OctoPrint turns build isolation off for packages that only have a setup.py."""
    p = Path(source)
    if p.is_dir():
        return (p / "pyproject.toml").exists()
    try:
        with zipfile.ZipFile(p) as z:
            return any(re.fullmatch(r"([^/]+/)?pyproject\.toml", n) for n in z.namelist())
    except (OSError, zipfile.BadZipFile):
        return False


def plugin_keys(overlay_site):
    """Keys of the OctoPrint plugins registered by the packages of the overlay."""
    keys = {}
    for ep in Path(overlay_site).glob("*.dist-info/entry_points.txt"):
        section = None
        for line in ep.read_text("utf-8", "replace").splitlines():
            line = line.strip()
            if line.startswith("["):
                section = line.strip("[]")
            elif section == "octoprint.plugin" and "=" in line:
                key, module = (x.strip() for x in line.split("=", 1))
                keys[key] = module.split(":")[0]
    return keys


def dist_name(x):
    return re.sub(r"[-_.]+", "-", x).lower()


def dists(site):
    """{name: version} of the packages installed right there."""
    out = {}
    for d in Path(site).glob("*.dist-info"):
        name, _, version = d.name[:-len(".dist-info")].rpartition("-")
        out[dist_name(name)] = version
    return out


def requirements(site):
    """Requirements of the plugin packages, without the ones of their extras."""
    out = []
    for ep in Path(site).glob("*.dist-info/entry_points.txt"):
        if "octoprint.plugin]" in ep.read_text("utf-8", "replace"):
            for line in (ep.parent / "METADATA").read_text("utf-8", "replace").splitlines():
                if not line:
                    break
                if line.lower().startswith("requires-dist:") and not re.search(r"\bextra\s*==", line):
                    out.append(line.split(":", 1)[1].strip())
    return out


def free_port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


class Api:
    def __init__(self, port):
        self.base = f"http://127.0.0.1:{port}"

    def __call__(self, path, data=None, raw=None, ctype="application/json", key=True, timeout=30):
        body = raw if raw is not None else (json.dumps(data).encode() if data is not None else None)
        req = urllib.request.Request(self.base + path, data=body)
        if key:
            req.add_header("X-Api-Key", APIKEY)
        if body is not None:
            req.add_header("Content-Type", ctype)
        try:
            with urllib.request.urlopen(req, timeout=timeout) as r:
                return r.status, r.read()
        except urllib.error.HTTPError as e:
            return e.code, e.read()
        except (OSError, http.client.HTTPException) as e:
            return 0, str(e).encode()


def wait(cond, seconds, step=0.5):
    end = time.time() + seconds
    while time.time() < end:
        if cond():
            return True
        time.sleep(step)
    return False


def exercise(api, steps):
    """What a user does in the first minute. Each step records if it worked."""
    code, _ = api("/", key=False, timeout=60)
    steps["page"] = code == 200
    code, _ = api("/api/settings")
    steps["settings"] = code == 200
    code, body = api("/plugin/pluginmanager/plugins")
    plugins = json.loads(body)["plugins"] if code == 200 else []

    def state():
        c, b = api("/api/connection")
        return json.loads(b)["current"]["state"] if c == 200 else ""

    api("/api/connection", {"command": "connect", "port": "VIRTUAL", "baudrate": 115200})
    steps["connect"] = wait(lambda: state() == "Operational", 40)
    if steps["connect"]:
        b = "probeboundary"
        raw = (f'--{b}\r\nContent-Disposition: form-data; name="file"; filename="probe.gcode"\r\n'
               f"Content-Type: text/plain\r\n\r\n{GCODE}\r\n--{b}--\r\n").encode()
        code, _ = api("/api/files/local", raw=raw, ctype=f"multipart/form-data; boundary={b}")
        steps["upload"] = code in (200, 201)
        api("/api/files/local/probe.gcode", {"command": "select", "print": True})

        def done():
            c, r = api("/api/job")
            return c == 200 and (json.loads(r).get("progress") or {}).get("completion") == 100

        steps["print"] = wait(done, 60)
        time.sleep(2)
        api("/api/connection", {"command": "disconnect"})
        time.sleep(1)
    return plugins


def probe(base, source=None, keep=None):
    tmp = Path(tempfile.mkdtemp(prefix="probe-"))
    res = {"octoprint": None, "installed": None, "keys": {}, "started": False, "steps": {},
           "plugins": {}, "log": "", "install_log": "", "old_tools": False, "replaced": None}
    try:
        home = tmp / "home"
        home.mkdir()
        py = make_overlay(base, tmp / "venv")
        if source:
            cmd = [f"{base}/bin/python", "-m", "pip", "--python", py, "install", "--no-cache-dir"]
            isolated = has_pyproject(source)
            if not isolated:
                cmd.append("--no-build-isolation")
            code, out = run(cmd + [str(source)], home, 600)
            if code != 0 and not isolated:
                # many installs still have the build tools of the day the plugin was added
                run(cmd + OLD_TOOLS, home, 300)
                code, out = run(cmd + [str(source)], home, 600)
                res["old_tools"] = code == 0
            res["install_log"] = out[-6000:]
            res["installed"] = code == 0
            if code != 0:
                return res
            site = site_packages(py)
            res["replaced"] = dists(site).get("octoprint")
            if res["replaced"]:
                # pip swapped OctoPrint for another version. To test the plugin anyway, leave it as if it had
                # been there before the update: OctoPrint's own packages win, only what is missing is added.
                have = dists(site_packages(f"{base}/bin/python"))
                need = [r for r in requirements(site)
                        if dist_name(re.match(r"[\w.-]+", r)[0]) not in have]
                shutil.rmtree(tmp / "venv")
                py = make_overlay(base, tmp / "venv")
                if res["old_tools"]:
                    run(cmd + OLD_TOOLS, home, 300)
                code, out = run(cmd + ["--no-deps", str(source)], home, 600)
                if code == 0 and need:
                    code, out = run([c for c in cmd if c != "--no-build-isolation"] + need, home, 600)
                res["install_log"] += out[-6000:]
                if code != 0:
                    return res
                site = site_packages(py)
            res["keys"] = plugin_keys(site)
        data = tmp / "data"
        data.mkdir()
        (data / "config.yaml").write_text(CONFIG)
        octo = [py, "-m", "octoprint", "--basedir", str(data)]
        code, out = run(octo + ["user", "add", "admin", "--password", "probe", "--admin"], home, 120)
        users = data / "users.yaml"
        if not users.exists():
            res["log"] = out[-20000:]
            return res
        users.write_text(re.sub(r"(?m)^(\s+apikey:).*$", rf"\1 '{APIKEY}'", users.read_text()))
        port = free_port()
        with open(tmp / "out.txt", "wb") as f:
            p = subprocess.Popen(octo + ["serve", "--host", "127.0.0.1", "--port", str(port)],
                                 env=clean_env(home, **FAKE_PINS), cwd=home, stdout=f, stderr=f,
                                 stdin=subprocess.DEVNULL, start_new_session=True)
        try:
            api = Api(port)
            wait(lambda: p.poll() is not None or api("/online.txt", key=False)[0] == 200, 120)
            code, body = api("/api/version")
            res["started"] = code == 200
            if res["started"]:
                res["octoprint"] = json.loads(body)["server"]
                time.sleep(2)
                listed = exercise(api, res["steps"])
                res["plugins"] = {x["key"]: {k: x.get(k) for k in ("name", "version", "enabled", "incompatible")}
                                  for x in listed if not x.get("bundled")}
        finally:
            try:
                os.killpg(p.pid, signal.SIGTERM)
                p.wait(15)
            except (ProcessLookupError, subprocess.TimeoutExpired):
                pass
            try:
                os.killpg(p.pid, signal.SIGKILL)
            except ProcessLookupError:
                pass
        log = data / "logs" / "octoprint.log"
        text = log.read_text("utf-8", "replace") if log.exists() else (tmp / "out.txt").read_text("utf-8", "replace")
        res["log"] = text.replace(str(tmp), "<tmp>").replace(str(base), "<base>")[:2_000_000]
        return res
    finally:
        if keep:
            shutil.copytree(tmp, keep, dirs_exist_ok=True, symlinks=True)
        shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    a = argparse.ArgumentParser()
    a.add_argument("--base", required=True)
    a.add_argument("--plugin")
    a.add_argument("--out")
    o = a.parse_args()
    r = probe(os.path.abspath(o.base), os.path.abspath(o.plugin) if o.plugin else None)
    text = json.dumps(r, indent=1)
    Path(o.out).write_text(text) if o.out else print(text)
    sys.exit(0)
