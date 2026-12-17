"""Compare one plugin on the old and on the new OctoPrint.

Only the difference counts: an error that shows up in both (no camera, no GPIO,
no account configured) says nothing about OctoPrint 2.
"""
import re

RECORD = re.compile(r"^\d{4}-\d\d-\d\d \d\d:\d\d:\d\d,\d{3} - (\S+) - ([A-Z]+) - (.*)$")
FRAME = re.compile(r'File "([^"]+)", line (\d+), in (\S+)')
EXC = re.compile(r"^(\w[\w.]*(?:Error|Exception|Exit|Interrupt|NotFound|Warning|Timeout)\b.*)$")
# an import or attribute of OctoPrint itself that is not there
REMOVED = re.compile(r"^(?:ImportError: cannot import name .* from 'octoprint[.']"
                     r"|ModuleNotFoundError: No module named 'octoprint[.']"
                     r"|AttributeError: module 'octoprint[.'])")
ORDER = ["broken", "errors", "downgrades", "no-new-errors", "already-broken", "not-installable", "untested"]


def records(log):
    out = []
    for line in log.splitlines():
        m = RECORD.match(line)
        if m:
            out.append({"logger": m[1], "level": m[2], "text": m[3], "extra": []})
        elif out:
            out[-1]["extra"].append(line)
    return out


def own_frames(extra, modules):
    """(file relative to the package, line, function) of the frames inside the plugin."""
    out = []
    for line in extra:
        m = FRAME.search(line)
        if not m or "<tmp>/venv/" not in m[1]:
            continue
        path = m[1].split("/site-packages/", 1)[-1]
        if any(path == mod + ".py" or path.startswith(mod.replace(".", "/") + "/") for mod in modules):
            out.append((path, int(m[2]), m[3]))
    return out


def normalise(text):
    """Drop what changes between runs, so the same error compares equal."""
    text = re.sub(r"0x[0-9a-f]+", "0x…", text)
    text = re.sub(r"<(tmp|base)>\S*", "<path>", text)
    return re.sub(r"\d+(\.\d+)?", "N", text).strip()


def plugin_errors(result):
    """Errors of the log that belong to the plugin, without repeats."""
    keys, modules = list(result["keys"]), list(result["keys"].values())
    found = {}
    for r in records(result["log"]):
        if r["level"] not in ("ERROR", "CRITICAL"):
            continue
        frames = own_frames(r["extra"], modules)
        mine = bool(frames) or any(
            r["logger"] == f"octoprint.plugins.{k}" or r["logger"].startswith(f"octoprint.plugins.{k}.")
            or re.search(rf"\bplugin {re.escape(k)}(?![\w-])", r["text"]) for k in keys)
        if not mine:
            continue
        exc = next((x.strip() for x in reversed(r["extra"]) if EXC.match(x.strip())), "")
        exc = re.sub(r" \(<(?:tmp|base)>[^)]*\)", "", exc)
        sig = normalise(exc or r["text"])
        found.setdefault(sig, {"message": (exc or r["text"])[:300], "sig": sig,
                               "where": f"{frames[-1][0]}:{frames[-1][1]}" if frames else None,
                               "context": r["text"][:200]})
    return list(found.values())


def loaded(result):
    return bool(result["keys"]) and all(
        (result["plugins"].get(k) or {}).get("enabled") for k in result["keys"])


def why_not_loaded(result):
    """One line with the reason a plugin did not load, or None."""
    errors = plugin_errors(result)
    if errors:
        return errors[-1]["message"]
    for r in records(result["log"]):
        # OctoPrint writes the display name here, and this is the only plugin that is not bundled
        if re.match(r"Plugin .* (is not compatible to|can't be compiled under) Python", r["text"]):
            return r["text"][:300]
    if any((result["plugins"].get(k) or {}).get("incompatible") for k in result["keys"]):
        return "it declares itself incompatible"
    return None


def verdict(old, new):
    """Like compare(), and looks at what pip did to OctoPrint itself."""
    v = compare(old, new)
    if new.get("replaced") and not old.get("replaced"):
        v["replaced"] = new["replaced"]
        if v["verdict"] not in ("broken", "errors"):
            v["kept"] = v["verdict"]
            v["verdict"] = "downgrades"
            v["reason"] = "installing it makes pip replace OctoPrint with " + new["replaced"]
    return v


def compare(old, new):
    """{'verdict', 'reason', 'errors'}: errors are only the ones that are new."""
    def out(v, reason, errors=()):
        return {"verdict": v, "reason": reason,
                "errors": [{k: e[k] for k in ("message", "where", "context")} for e in errors]}

    if not old["installed"] and not new["installed"]:
        return out("not-installable", "pip could not install it on either version")
    if not old["installed"]:
        return out("untested", "pip could not install it on the old version, so there is nothing to compare")
    if not new["installed"]:
        return out("broken", "pip cannot install it next to the new version")
    if not old["keys"]:
        return out("untested", "the package does not register a plugin")
    if not old["started"]:
        return out("untested", "the old version did not start with it")
    if not new["started"]:
        return out("broken", "OctoPrint does not start with it", plugin_errors(new))
    before = {e["sig"] for e in plugin_errors(old)}
    fresh = [e for e in plugin_errors(new) if e["sig"] not in before]
    if not loaded(old):
        # whatever stopped it on the old version, this one has no way around it
        gone = [e for e in fresh if REMOVED.search(e["message"])]
        why = why_not_loaded(old)
        if loaded(new):
            v = out("errors" if fresh else "no-new-errors", "it loads on the new version, but not on the old one", fresh)
            return {**v, "old_error": why}
        v = (out("broken", "it needs something that the new version removed", gone) if gone else
             out("already-broken", "it does not load on the old version either", fresh))
        return {**v, "old_error": why}
    if not loaded(new):
        return out("broken", "it no longer loads", fresh)
    lost = [s for s, ok in old["steps"].items() if ok and not new["steps"].get(s)]
    if lost:
        return out("broken", "with it enabled, this stops working: " + ", ".join(lost), fresh)
    if fresh:
        return out("errors", "it loads, but raises errors it did not raise before", fresh)
    return out("no-new-errors", "it loads and no new error was logged")
