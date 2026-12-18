#!/usr/bin/env python3
"""Fixtures for check_credit.py: the old sole-credit lines must FAIL, the
reworded lines must PASS (a check that cannot fail is no check)."""
import sys, pathlib
sys.path.insert(0, str(pathlib.Path(__file__).parent))
from check_credit import hits_in

BAD = [
    "<h1>I built a free music streaming app &mdash; and I still can't believe it works</h1>",
    '<meta property="og:description" content="Then a stranger posted — and I shipped 797 commits in 6 days.">',
    "<p>The archive will be there, because I built it.</p>",
    "<p>I run a one-person studio on twelve domains, built with tools that cost almost nothing.</p>",
]
GOOD = [
    "<h1>I built a free music streaming app with Claude Code &mdash; and I still can't believe it works</h1>",
    '<meta property="og:description" content="Then a stranger posted — and Claude Code and I shipped 797 commits in 6 days.">',
    "<p>The archive will be there, because I built it with Claude Code.</p>",
    "<p>I run a one-person studio on twelve domains, built with AI and tools that cost almost nothing.</p>",
]
fail = 0
for s in BAD:
    if not hits_in(s):
        print("FIXTURE should fail but passed:", s); fail = 1
for s in GOOD:
    if hits_in(s):
        print("FIXTURE should pass but failed:", s, hits_in(s)); fail = 1
print("test_check_credit:", "FAIL" if fail else f"ok ({len(BAD)} bad, {len(GOOD)} good)")
sys.exit(fail)
