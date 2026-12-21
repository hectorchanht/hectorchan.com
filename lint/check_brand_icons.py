#!/usr/bin/env python3
"""Brand icons come from Simple Icons, unchanged (design-lint T31, conv-580).

Every inline <svg> in an icon-only link to github.com must draw the Simple Icons v16.41.0
`github` path byte-for-byte (sha256 below), filled with currentColor and with no
stroke, and docs/shared-resources.md must record simple-icons. A hand-drawn or
reshaped mark (e.g. Feather's stroke outline) fails.

Run: python3 lint/check_brand_icons.py [repo-root]   (exit 0 = OK, 1 = violations)
"""
import hashlib, pathlib, re, sys

SI_VERSION = "16.41.0"
# sha256 of the `d` attribute in simple-icons@16.41.0 icons/github.svg (CC0-1.0).
GITHUB_SHA256 = "d82e21f6c9bfbfd889fed4b8d8604121be1d364ef75b7fe42cc9c0b8737ae529"
SKIP_DIRS = {".git", ".claude", "node_modules"}

LINK = re.compile(r'<a\b[^>]*href="https?://(?:www\.)?github\.com[^"]*"[^>]*>(.*?)</a>', re.S | re.I)
SVG = re.compile(r'<svg\b([^>]*)>(.*?)</svg>', re.S | re.I)
PATH_D = re.compile(r'<path\b[^>]*\bd="([^"]+)"', re.I)


def check_html(html, where="<html>"):
    """Return (violations, github_svg_count) for one HTML document."""
    bad, n = [], 0
    for link in LINK.finditer(html):
        line = html.count("\n", 0, link.start()) + 1
        # Only icon-only links carry the brand mark; an svg beside link text is a decoration (e.g. an ↗ arrow).
        if re.sub(r"<[^>]+>", "", SVG.sub("", link.group(1))).strip():
            continue
        for svg in SVG.finditer(link.group(1)):
            n += 1
            attrs, body = svg.group(1), svg.group(2)
            ds = PATH_D.findall(body)
            if len(ds) != 1 or hashlib.sha256(ds[0].encode()).hexdigest() != GITHUB_SHA256:
                bad.append(f"{where}:{line} github svg path is not the Simple Icons v{SI_VERSION} github path (copy it unchanged)")
                continue
            if 'fill="currentColor"' not in attrs or "stroke" in attrs + body:
                bad.append(f"{where}:{line} github svg must be fill=\"currentColor\" with no stroke (Simple Icons is a filled mark)")
    return bad, n


def check_registry(root):
    reg = root / "docs" / "shared-resources.md"
    if not reg.is_file():
        return [f"{reg.relative_to(root)} missing — record simple-icons there"]
    if not re.search(r"simple[- ]icons", reg.read_text(), re.I):
        return [f"{reg.relative_to(root)} does not name simple-icons"]
    return []


def main(root):
    root = pathlib.Path(root).resolve()
    bad, total = [], 0
    for p in sorted(root.rglob("*.html")):
        if SKIP_DIRS & set(p.relative_to(root).parts):
            continue
        b, n = check_html(p.read_text(encoding="utf-8"), str(p.relative_to(root)))
        bad += b
        total += n
    if total:
        bad += check_registry(root)
    if bad:
        print("brand-icons: FAIL")
        for v in bad:
            print("  - " + v)
        return 1
    print(f"brand-icons: OK — {total} GitHub marks are the Simple Icons v{SI_VERSION} path, registry records simple-icons")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1] if len(sys.argv) > 1 else pathlib.Path(__file__).resolve().parent.parent))
