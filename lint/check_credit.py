#!/usr/bin/env python3
"""Credit check (conv-556): a first-person build claim ("I built / I made /
I shipped ...") must credit the AI co-builder in the same sentence, because the
product repos' history shows Claude Code co-authors. Fails on a sole-credit
sentence. Usage: check_credit.py [root]  (exit 1 on any hit)."""
import html, pathlib, re, sys

CLAIM = re.compile(r"\bI\s+(built|made|shipped)\b|one[- ]person studio", re.I)
CREDIT = re.compile(r"\bClaude\b|\bAI\b", re.I)


def sentences(text):
    text = html.unescape(re.sub(r"<[^>]+>", " ", text))
    return [s.strip() for s in re.split(r"(?<=[.!?])\s+|\n", text) if s.strip()]


def hits_in(text):
    out = []
    for attr in re.findall(r'(?:content|data-title-en)="([^"]*)"', text):
        out += [s for s in sentences(attr) if CLAIM.search(s) and not CREDIT.search(s)]
    out += [s for s in sentences(text) if CLAIM.search(s) and not CREDIT.search(s)]
    return out


def main(root):
    bad = []
    for p in sorted(pathlib.Path(root).glob("**/*.html")):
        if any(part.startswith(".") for part in p.parts):
            continue
        bad += [f"{p}: {s[:140]}" for s in hits_in(p.read_text(encoding="utf-8"))]
    for b in bad:
        print("SOLE-CREDIT", b)
    print(f"check_credit: {len(bad)} hit(s)")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1] if len(sys.argv) > 1 else "."))
