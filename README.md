# octoprint2-plugins

Which plugins of the [OctoPrint plugin repository](https://plugins.octoprint.org) still work after updating to OctoPrint 2?

OctoPrint 2.0 removed APIs that had been deprecated for years. The plugins that still used them stop loading, or load and fail later. This project installs each plugin on OctoPrint 1.11 and on OctoPrint 2, uses both for a minute and compares the logs.

**Results: https://jesusborobia3.github.io/octoprint2-plugins/**, refreshed every Thursday, with an [RSS feed](https://jesusborobia3.github.io/octoprint2-plugins/feed.xml) of changes. The data is in [`data/index.json`](data/index.json).

Unofficial: not affiliated with the OctoPrint project.

## What is tested

For each plugin, with the archive that OctoPrint's plugin manager would download:

1. Install it with pip next to each OctoPrint, on Python 3.11.
2. Start the server, open the page and read the settings.
3. Connect to OctoPrint's virtual printer, upload a small G-code file and print it.
4. Collect the errors that belong to the plugin. Only the ones that OctoPrint 1.11 did not log count.

Both versions get a fake `RPi.GPIO` whose pins do nothing, and the mock pins of `gpiozero`, so plugins that use them can load. If pip fails, it is tried again with `setuptools<66`, which still has what old `setup.py` files import.

If something looks broken, the whole comparison runs again, and it is reported only if both runs agree.

| Verdict | Meaning |
|---|---|
| `broken` | It loaded on 1.11 and does not on 2, or it needs an OctoPrint API that 2 removed, or the page, the connection or the print stops working with it |
| `errors` | It loads on 2, but logs errors that it did not log on 1.11 |
| `downgrades` | Installing it makes pip replace OctoPrint 2 with 1.11, because their requirements do not fit together. It is then tested as if it had been there before the update (`kept`) |
| `no-new-errors` | It loads and nothing new was logged |
| `already-broken` | It does not load on this 1.11 setup either |
| `not-installable` | pip could not install it on either |
| `untested` | No comparison was possible |

## What is not tested

- **The browser side.** A plugin whose JavaScript fails on OctoPrint 2 can still show `no-new-errors`.
- **Real hardware, accounts and settings.** Plugins run with their default settings, without cameras, sensors or a Raspberry Pi. Pins are fake: they accept everything and never change.
- **Other Python versions.** Everything runs on Python 3.11. A plugin marked `already-broken` may load on an older Python with 1.11; `old_error` says what stopped it here.
- **Plugins together.** Each one runs alone. Some rows depend on that: a plugin that uses `octoprint.util.comm` without importing it fails alone, and works if another plugin imported it first.
- **Every feature.** `no-new-errors` is not a promise that everything in the plugin works.

## Check your own plugin

This runs the plugin's code, so do it only with plugins you trust.

```
python3.11 -m venv old && old/bin/pip install 'octoprint==1.11.*' wheel
python3.11 -m venv new && new/bin/pip install 'octoprint>=2,<3' wheel
python3 -m probe.run --base old --plugin path/to/plugin --out old.json
python3 -m probe.run --base new --plugin path/to/plugin --out new.json
python3 -c "import json; from probe.verdict import verdict; print(json.dumps(verdict(json.load(open('old.json')), json.load(open('new.json'))), indent=1))"
```

To find deprecated calls in the source of a plugin, use [octoscanner](https://github.com/jacopotediosi/octoscanner). The official [migration guide](https://docs.octoprint.org/en/main/plugins/migration_2_0_0.html) lists every change.

## Known issues and fixes

[`data/links.json`](data/links.json) holds links to an issue or a pull request for plugins with problems. They are added by hand and shown only while the test still finds a problem. Pull requests with more are welcome.

## Wrong row?

Open an issue with the plugin id. Rows are only changed by fixing the test, not by hand.

The code was written by an AI agent. MIT license.
