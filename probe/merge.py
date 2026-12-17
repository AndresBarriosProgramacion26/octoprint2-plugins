"""Merge the shards into data/index.json and log verdict changes in data/events.json.

The shards come from jobs that ran third-party code, so they are read as
untrusted input: unknown ids, fields and verdicts are dropped, text is cut.

    python -m probe.merge shards/*.json
"""
import argparse
import datetime
import json
import re
from collections import Counter
from pathlib import Path

from .sweep import REGISTRY, get
from .verdict import ORDER

HEX = {"sha256": 64, "commit": 40}


def text(x, n):
    return re.sub(r"[\x00-\x1f\x7f]", " ", x)[:n] if isinstance(x, str) else None


def url(x):
    return x if isinstance(x, str) and re.fullmatch(r"https?://[^\s\"'<>]+", x) else None


def clean(row):
    if not isinstance(row, dict) or row.get("verdict") not in ORDER:
        return None
    out = {"verdict": row["verdict"], "reason": text(row.get("reason"), 200), "errors": []}
    for e in (row.get("errors") if isinstance(row.get("errors"), list) else [])[:10]:
        if isinstance(e, dict):
            out["errors"].append({k: text(e.get(k), 300) for k in ("message", "where", "context")})
    out["version"] = text(row.get("version"), 40)
    if row.get("detail"):
        out["detail"] = text(row["detail"], 300)
    if row.get("old_error"):
        out["old_error"] = text(row["old_error"], 300)
    if isinstance(row.get("replaced"), str) and re.fullmatch(r"[\w.+]{1,20}", row["replaced"]):
        out["replaced"] = row["replaced"]
    if row.get("kept") in ORDER:
        out["kept"] = row["kept"]
    if row.get("old_tools") is True:
        out["old_tools"] = True
    for k, n in HEX.items():
        v = row.get(k)
        out[k] = v if isinstance(v, str) and re.fullmatch(f"[0-9a-f]{{{n}}}", v) else None
    v = row.get("octoprint")
    out["octoprint"] = [text(x, 20) for x in v[:2]] if isinstance(v, list) else [None, None]
    return out


def merge(registry, shards, previous, today):
    fresh = {}
    for rows in shards:
        for r in rows if isinstance(rows, list) else []:
            c = clean(r)
            if c and isinstance(r.get("id"), str):
                fresh[r["id"]] = {**c, "checked": today}
    before = {r["id"]: r for r in previous.get("plugins", [])}
    rows, events = [], []
    for p in registry:
        got = fresh.get(p["id"])
        if not got:  # its shard was lost: keep what we knew
            got = {k: v for k, v in before.get(p["id"], {}).items() if k in
                   ("verdict", "reason", "errors", "version", "detail", "old_error", "old_tools", "replaced", "kept",
                    "sha256", "commit", "octoprint", "checked")}
            got = got or {"verdict": "untested", "reason": "not run yet", "errors": [], "checked": None}
        stats = p.get("stats") or {}
        rows.append({"id": p["id"], "title": text(p.get("title"), 120), "author": text(str(p.get("author") or ""), 120),
                     "page": url(p.get("page")), "homepage": url(p.get("homepage")),
                     "instances": stats.get("instances_month") or 0, "abandoned": bool(p.get("abandoned")), **got})
        was = before.get(p["id"])
        if was and was["verdict"] != got["verdict"] and "untested" not in (was["verdict"], got["verdict"]):
            events.append({"date": today, "id": p["id"], "title": rows[-1]["title"], "from": was["verdict"],
                           "to": got["verdict"], "version": got.get("version")})
    rows.sort(key=lambda r: (-r["instances"], r["id"].lower()))
    versions = [Counter(r["octoprint"][i] for r in rows if r.get("octoprint") and r["octoprint"][i]).most_common(1)
                for i in (0, 1)]
    return {"generated": today, "old": versions[0][0][0] if versions[0] else None,
            "new": versions[1][0][0] if versions[1] else None, "plugins": rows}, events


def main():
    a = argparse.ArgumentParser()
    a.add_argument("shards", nargs="+")
    a.add_argument("--registry", default=REGISTRY)
    a.add_argument("--data", default="data")
    o = a.parse_args()
    index, log = Path(o.data, "index.json"), Path(o.data, "events.json")
    previous = json.loads(index.read_text()) if index.exists() else {}
    shards = [json.loads(Path(s).read_text()) for s in o.shards]
    new, events = merge(json.loads(get(o.registry)), shards, previous, datetime.date.today().isoformat())
    index.write_text(json.dumps(new, indent=1, ensure_ascii=False) + "\n")
    old = json.loads(log.read_text()) if log.exists() else []
    log.write_text(json.dumps((events + old)[:500], indent=1, ensure_ascii=False) + "\n")
    print(dict(Counter(r["verdict"] for r in new["plugins"])), len(events), "changes")


if __name__ == "__main__":
    main()
