# Chrome — shared Dawn component

The header, footer and chrome CSS on every hectorchan.com page come from the
ONE shared Dawn chrome component, https://dawnstudio.app/lib/dawn-chrome/v1/dawn-chrome.mjs
(source: hectorchanht/dawn-studio lib/dawn-chrome/v1). This site keeps only its
props in `/dawn-chrome.json`. Pages carry generated marker regions
(`<!--dawn-chrome:header-->` …): never hand-edit them.

    curl -sO https://dawnstudio.app/lib/dawn-chrome/v1/dawn-chrome.mjs
    node dawn-chrome.mjs sync .     # after editing dawn-chrome.json or a canon change
    rm dawn-chrome.mjs
    python3 chrome/check_chrome.py  # CI gate: fails on drift or hand-rolled chrome

`header.html` / `footer.html` here are generated reference renders (written by
`sync`, verified by `check`).
