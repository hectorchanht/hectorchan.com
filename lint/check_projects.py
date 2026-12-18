#!/usr/bin/env python3
"""Custom domain is the shown link (Dawn-App-Playbook §E, conv-559).

Every project card on hectorchan.com is checked against projects.json:
  P1  each card is a registered project (no card is assumed)
  P2  each registry entry is explicit: customDomain, or customDomain null
      with noCustomDomain (why) and subdomain (the host it may use)
  P3  a project with a custom domain never shows or links a hectorchan.com
      subdomain (href, title, aria-label or visible text)
  P4  the card's main link goes to the custom domain (or, without one, to
      the registered subdomain)
  P5  every registry entry has a card on the page (no stale registry)
  P6  no page anywhere names <slug>.hectorchan.com for a project that has
      a custom domain
Hosts are compared exactly after parsing (WHATWG-style), never by substring.

Usage:
  python3 lint/check_projects.py            # repo: index.html cards + P6 on every .html
  python3 lint/check_projects.py --live URL # the deployed page; also checks each
                                            # custom domain answers (HTTP < 400)
Exit 0 = OK (prints 'projects: OK'), 1 = violations, 2 = usage / fetch error.
Python 3 standard library only.
"""
import json, pathlib, re, sys, urllib.parse, urllib.request
from html.parser import HTMLParser

ROOT = pathlib.Path(__file__).resolve().parent.parent
HOST_RE = re.compile(r"(?<![a-z0-9.-])(?:[a-z0-9](?:[a-z0-9-]*[a-z0-9])?\.)+[a-z]{2,}(?![a-z0-9-])", re.I)
CARD_CLASSES = {"card", "app-card"}
UA = {"user-agent": "hectorchan-projects-lint", "cache-control": "no-cache"}


class Cards(HTMLParser):
    """Collect <article class="card|app-card"> blocks: hrefs, attrs, text, main link."""

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.cards, self.cur, self.depth, self.in_h3, self.h3_link = [], None, 0, False, None

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if self.cur is None:
            if tag == "article" and CARD_CLASSES & set((a.get("class") or "").split()):
                self.cur = {"hrefs": [], "attrs": [], "text": [], "title": [], "main": None}
                self.depth = 1
            return
        if tag == "article":
            self.depth += 1
        if tag == "h3":
            self.in_h3 = True
        for k in ("href", "title", "aria-label", "content"):
            if a.get(k):
                self.cur["attrs"].append(a[k])
        if tag == "a" and a.get("href"):
            self.cur["hrefs"].append(a["href"])
            if self.in_h3 and self.cur["main"] is None:
                self.cur["main"] = a["href"]

    def handle_endtag(self, tag):
        if self.cur is None:
            return
        if tag == "h3":
            self.in_h3 = False
        if tag == "article":
            self.depth -= 1
            if self.depth == 0:
                self.cur["text"] = " ".join(" ".join(self.cur["text"]).split())
                self.cur["title"] = " ".join(" ".join(self.cur["title"]).split())
                self.cards.append(self.cur)
                self.cur = None

    def handle_data(self, data):
        if self.cur is not None:
            self.cur["text"].append(data)
            if self.in_h3:
                self.cur["title"].append(data)


def host_of(url):
    try:
        h = urllib.parse.urlsplit(url).hostname
    except ValueError:
        return None
    return h.lower().rstrip(".") if h else None


def under(host, zone):
    """host is zone itself or a subdomain of it — exact label match."""
    return host == zone or host.endswith("." + zone)


def hosts_in(strings):
    out = set()
    for s in strings:
        h = host_of(s) if "://" in s else None
        if h:
            out.add(h)
        for m in HOST_RE.findall(s):
            out.add(m.lower().rstrip("."))
    return out


def registry_errors(reg):
    errs = []
    zone = reg.get("subdomainZone")
    if not zone:
        errs.append("P2 projects.json: subdomainZone missing")
    seen = set()
    for p in reg.get("projects", []):
        slug = p.get("slug") or "?"
        if slug in seen:
            errs.append(f"P2 projects.json: slug '{slug}' listed twice")
        seen.add(slug)
        cd = p.get("customDomain", "MISSING")
        if cd == "MISSING":
            errs.append(f"P2 projects.json '{slug}': customDomain not set — give the domain, or null with noCustomDomain + subdomain")
        elif cd is None:
            if not (p.get("noCustomDomain") or "").strip():
                errs.append(f"P2 projects.json '{slug}': customDomain is null but noCustomDomain (why) is empty — never assumed")
            if not p.get("subdomain"):
                errs.append(f"P2 projects.json '{slug}': customDomain is null but no subdomain is registered")
        else:
            if zone and under(cd.lower(), zone):
                errs.append(f"P2 projects.json '{slug}': customDomain {cd} is a {zone} subdomain, not a domain of its own")
            if p.get("noCustomDomain"):
                errs.append(f"P2 projects.json '{slug}': has customDomain and noCustomDomain — pick one")
    return errs


def match(card, projects):
    hits = []
    repos = {urllib.parse.urlsplit(h).path.strip("/").lower() for h in card["hrefs"] if host_of(h) == "github.com"}
    title = card["title"].strip().lower()
    for p in projects:
        if (p.get("repo") or "").lower() in repos or p.get("name", "").lower() == title or p["slug"] == title:
            hits.append(p)
    return hits


def check_cards(html, reg, where):
    errs = []
    zone = reg["subdomainZone"]
    parser = Cards()
    parser.feed(html)
    found = set()
    if not parser.cards:
        return [f"P1 {where}: no project cards found (<article class=\"card|app-card\">) — lint would pass silently"]
    for c in parser.cards:
        label = c["title"] or (c["main"] or "?")
        hits = match(c, reg["projects"])
        if len(hits) != 1:
            why = "no registry entry" if not hits else "matches " + ", ".join(p["slug"] for p in hits)
            errs.append(f"P1 {where}: card '{label}' — {why}; add it to projects.json (custom domain, or explicit noCustomDomain)")
            continue
        p = hits[0]
        found.add(p["slug"])
        main = host_of(c["main"] or "")
        if p.get("customDomain"):
            cd = p["customDomain"].lower()
            bad = sorted(h for h in hosts_in(c["attrs"] + [c["text"]]) if under(h, zone) and h != zone)
            for h in bad:
                errs.append(f"P3 {where}: '{label}' shows/links {h} but its custom domain is {cd}")
            if main not in (cd, "www." + cd):
                errs.append(f"P4 {where}: '{label}' main link goes to {main or 'nothing'}, expected {cd}")
        else:
            sub = p["subdomain"].lower()
            if main != sub:
                errs.append(f"P4 {where}: '{label}' main link goes to {main or 'nothing'}, registry says {sub}")
    for p in reg["projects"]:
        if p["slug"] not in found:
            errs.append(f"P5 {where}: registry project '{p['slug']}' has no card — remove it from projects.json or add the card")
    return errs


def check_page_wide(html, reg, where):
    zone = reg["subdomainZone"]
    banned = {f"{p['slug']}.{zone}": p["customDomain"] for p in reg["projects"] if p.get("customDomain")}
    errs = []
    for h in sorted(hosts_in([html])):
        if h in banned:
            errs.append(f"P6 {where}: names {h} — that project's domain is {banned[h]}")
    return errs


def lint_html(html, reg, where, cards=True):
    errs = registry_errors(reg)
    if errs:
        return errs
    return (check_cards(html, reg, where) if cards else []) + check_page_wide(html, reg, where)


def fetch(url):
    return urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=30)


def main(argv):
    reg = json.loads((ROOT / "projects.json").read_text())
    errs = []
    if len(argv) == 2 and argv[0] == "--live":
        try:
            html = fetch(argv[1]).read().decode("utf-8", "replace")
        except Exception as e:
            print(f"projects: cannot fetch {argv[1]}: {e}")
            return 2
        errs = lint_html(html, reg, argv[1])
        for p in reg["projects"]:
            if p.get("customDomain"):
                url = f"https://{p['customDomain']}/"
                try:
                    code = fetch(url).status
                except urllib.error.HTTPError as e:
                    code = e.code
                except Exception as e:
                    code = str(e)
                if not isinstance(code, int) or code >= 400:
                    errs.append(f"P4 live: {p['slug']} custom domain {url} does not answer ({code})")
    elif not argv:
        index = ROOT / "index.html"
        errs = lint_html(index.read_text(), reg, "index.html")
        for f in sorted(ROOT.rglob("*.html")):
            rel = f.relative_to(ROOT).as_posix()
            if rel == "index.html" or rel.startswith(".git/"):
                continue
            errs += check_page_wide(f.read_text(errors="replace"), reg, rel)
    else:
        print(__doc__)
        return 2
    if errs:
        print("projects: FAIL — custom domain is the shown link (projects.json):")
        for e in errs:
            print("  - " + e)
        return 1
    print(f"projects: OK — {len(reg['projects'])} registered projects, every card shows its custom domain or a registered subdomain")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
