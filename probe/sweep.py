"""Probe one shard of the plugin repository on two OctoPrint versions.

    python -m probe.sweep --old VENV --new VENV --shard 0/16 --out shard-0.json

Runs third-party code (see probe/run.py).
"""
import argparse
import concurrent.futures as cf
import hashlib
import json
import os
import re
import tempfile
import traceback
import urllib.request
import zipfile
from pathlib import Path

from .run import probe
from .verdict import loaded, normalise, verdict

REGISTRY = "https://plugins.octoprint.org/plugins.json"
MAX_ARCHIVE = 200_000_000


def get(url, limit=MAX_ARCHIVE):
    req = urllib.request.Request(url, headers={"User-Agent": "octoprint2-plugins"})
    with urllib.request.urlopen(req, timeout=120) as r:
        data = r.read(limit + 1)
    if len(data) > limit:
        raise ValueError("the archive is too big")
    return data


def commit_of(path):
    """GitHub writes the commit id in the comment of the zip files it builds."""
    try:
        with zipfile.ZipFile(path) as z:
            c = z.comment.decode("ascii", "replace")
        return c if re.fullmatch(r"[0-9a-f]{40}", c) else None
    except (OSError, zipfile.BadZipFile):
        return None


def install_reason(log):
    lines = [x.strip() for x in log.splitlines()
             if re.search(r"error|Error|No module named|requires a different", x)]
    lines = [x for x in lines if not re.search(
        r"metadata-generation-failed|subprocess|did not run|See above|note:|Encountered error|Failed to build", x)]
    # the first real cause says more than "gcc failed"
    causes = [x for x in lines if re.search(r"\w+Error: |fatal error: |requires a different", x)]
    lines = causes or lines
    return re.sub(r"/tmp/\S+", "<tmp>", lines[-1])[:300] if lines else None


def check(plugin, old, new):
    row = {"id": plugin["id"]}
    with tempfile.TemporaryDirectory() as d:
        src = Path(d, "plugin.zip")
        try:
            data = get(plugin["archive"])
        except Exception as e:
            return {**row, "verdict": "untested", "reason": f"the archive could not be downloaded ({str(e)[:100]})", "errors": []}
        src.write_bytes(data)
        row["sha256"] = hashlib.sha256(data).hexdigest()
        row["commit"] = commit_of(src)
        a, b = probe(old, str(src)), probe(new, str(src))
        v = verdict(a, b)
        if v["verdict"] in ("broken", "errors"):
            # a second look, so a timeout or a race is not reported as a break
            again = verdict(probe(old, str(src)), probe(new, str(src)))
            sigs = {normalise(e["message"]) for e in again["errors"]}
            same = [e for e in v["errors"] if normalise(e["message"]) in sigs]
            if again["verdict"] != v["verdict"] or (v["verdict"] == "errors" and not same):
                v = {"verdict": "untested", "reason": "two runs gave different results", "errors": []}
            else:
                v["errors"] = same
        if a["octoprint"] and a["octoprint"] == b["octoprint"]:
            v = {"verdict": "untested", "reason": "both runs used the same OctoPrint", "errors": []}
        if v["verdict"] == "not-installable":
            v["detail"] = install_reason(b["install_log"])
        if a["old_tools"] or b["old_tools"]:
            v["old_tools"] = True
        seen = next(iter(b["plugins"].values()), None) or next(iter(a["plugins"].values()), {})
        row.update(v, version=seen.get("version"), octoprint=[a["octoprint"], b["octoprint"]],
                   loaded=[loaded(a), loaded(b)])
        return row


def safe_check(p, old, new):
    try:
        r = check(p, old, new)
    except Exception as e:
        traceback.print_exc()
        r = {"id": p["id"], "verdict": "untested", "reason": f"the probe failed ({type(e).__name__})", "errors": []}
    print(f"{r['verdict']:16} {r['id']}  {r['reason']}", flush=True)
    return r


def main():
    a = argparse.ArgumentParser()
    a.add_argument("--old", required=True)
    a.add_argument("--new", required=True)
    a.add_argument("--registry", default=REGISTRY)
    a.add_argument("--shard", default="0/1")
    a.add_argument("--jobs", type=int, default=3)
    a.add_argument("--out", required=True)
    a.add_argument("--only", help="comma separated plugin ids")
    o = a.parse_args()
    i, n = map(int, o.shard.split("/"))
    plugins = sorted(json.loads(get(o.registry)), key=lambda p: p["id"])
    if o.only:
        plugins = [p for p in plugins if p["id"] in o.only.split(",")]
    mine = plugins[i::n]
    old, new = os.path.abspath(o.old), os.path.abspath(o.new)
    with cf.ThreadPoolExecutor(o.jobs) as ex:
        rows = list(ex.map(lambda p: safe_check(p, old, new), mine))
    Path(o.out).write_text(json.dumps(rows, indent=1))


if __name__ == "__main__":
    main()
