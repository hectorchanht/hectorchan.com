#!/usr/bin/env python3
"""Fail if any hectorchan.com page's chrome drifts from the shared Dawn chrome.

One source for every Dawn surface: https://dawnstudio.app/lib/dawn-chrome/v1/dawn-chrome.mjs
(props for this site: /dawn-chrome.json). The current component is fetched on
every run, so a canon change not yet synced here fails this check.
"""
import pathlib, subprocess, sys, tempfile, urllib.request
root = pathlib.Path(__file__).resolve().parent.parent
URL = "https://dawnstudio.app/lib/dawn-chrome/v1/dawn-chrome.mjs"
with tempfile.TemporaryDirectory() as d:
    f = pathlib.Path(d) / "dawn-chrome.mjs"
    f.write_bytes(urllib.request.urlopen(urllib.request.Request(URL, headers={"cache-control": "no-cache", "user-agent": "dawn-chrome-check"}), timeout=30).read())
    r = subprocess.run(["node", str(f), "check", str(root)], capture_output=True, text=True)
    print(r.stdout + r.stderr, end="")
    # never a silent pass: the component must have run and said OK
    sys.exit(r.returncode or (0 if "dawn-chrome: OK" in r.stdout else 1))
