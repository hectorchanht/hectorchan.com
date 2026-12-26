#!/usr/bin/env python3
"""Static checks on the shipped pages: local links, assets, #fragments, sitemap, manifest, language blocks.

Run: python3 lint/test_site_integrity.py   (offline)
"""
import json, pathlib, re, unittest, urllib.parse
import xml.etree.ElementTree as ET
from html.parser import HTMLParser

ROOT = pathlib.Path(__file__).resolve().parent.parent
PAGES = sorted([*ROOT.glob("*.html"), *ROOT.glob("blog/*.html"), *ROOT.glob("admin/*.html")])
ORIGIN = "https://hectorchan.com"
LANGS = ["en", "yue", "cmn", "cmns"]


class Page(HTMLParser):
    def __init__(self, path):
        super().__init__()
        self.ids, self.urls, self.root, self.buttons, self.blocks = set(), [], {}, [], []
        self.feed(path.read_text(encoding="utf-8"))

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag == "html":
            self.root = a
        if a.get("id"):
            self.ids.add(a["id"])
        self.urls += [a[k] for k in ("href", "src") if a.get(k)]
        if tag == "meta" and a.get("property") == "og:image":
            self.urls.append(a["content"])
        if a.get("data-lang"):
            self.buttons.append(a["data-lang"])
        for c in (a.get("class") or "").split():
            if c.startswith("i18n-"):
                self.blocks.append((c[5:], "hidden" in a))


PARSED = {p: Page(p) for p in PAGES}
I18N = {p: d for p, d in PARSED.items() if d.buttons}


def local(url, page):
    """(file, fragment) for a same-site URL, else None."""
    base = f"{ORIGIN}/{page.relative_to(ROOT).as_posix()}"
    u = urllib.parse.urlsplit(urllib.parse.urljoin(base, url))
    if f"{u.scheme}://{u.netloc}" != ORIGIN:
        return None
    f = ROOT / urllib.parse.unquote(u.path).lstrip("/")
    return (f / "index.html" if f.is_dir() else f), u.fragment


class Site(unittest.TestCase):
    def test_pages_found(self):
        self.assertIn(ROOT / "index.html", PAGES)
        self.assertTrue(I18N)

    def test_local_links_and_fragments_resolve(self):
        bad = []
        for page, d in PARSED.items():
            for url in d.urls:
                hit = local(url, page)
                if not hit:
                    continue
                f, frag = hit
                if not f.is_file():
                    bad.append(f"{page.relative_to(ROOT)}: {url} -> missing file")
                elif frag and f in PARSED and frag not in PARSED[f].ids:
                    bad.append(f"{page.relative_to(ROOT)}: {url} -> missing #{frag}")
        self.assertEqual(bad, [])

    def test_sitemap_matches_blog_posts(self):
        ns = "{http://www.sitemaps.org/schemas/sitemap/0.9}"
        locs = [e.text for e in ET.parse(ROOT / "sitemap.xml").iter(ns + "loc")]
        self.assertEqual(len(locs), len(set(locs)))
        files = {local(u, ROOT / "index.html")[0] for u in locs}
        self.assertEqual(files, {ROOT / "index.html", *ROOT.glob("blog/*.html")})

    def test_manifest_icons_have_declared_size(self):
        for icon in json.loads((ROOT / "site.webmanifest").read_text())["icons"]:
            png = (ROOT / icon["src"].lstrip("/")).read_bytes()
            self.assertEqual(png[:8], b"\x89PNG\r\n\x1a\n")
            size = f"{int.from_bytes(png[16:20], 'big')}x{int.from_bytes(png[20:24], 'big')}"
            self.assertEqual(size, icon["sizes"], icon["src"])

    def test_every_post_has_all_four_languages(self):
        for page, d in I18N.items():
            with self.subTest(page.name):
                self.assertEqual(d.buttons, LANGS)
                counts = {l: sum(b == l for b, _ in d.blocks) for l in LANGS}
                self.assertEqual(len(set(counts.values())), 1, counts)
                self.assertGreater(counts["en"], 0)

    # conv-677: the footer double-click (app.js) is only a shortcut; the same action has a visible link.
    def test_footer_double_click_has_a_visible_console_link(self):
        for page in PAGES:
            html = page.read_text(encoding="utf-8")
            if "/app.js" not in html:
                continue
            with self.subTest(page.relative_to(ROOT).as_posix()):
                footer = re.search(r"<footer\b.*?</footer>", html, re.S).group(0)
                self.assertRegex(footer, r'<a href="/admin/">Console</a>')

    # conv-676: one button source (styles.css), and an unselected language button has a fill of its own.
    def test_buttons_come_from_styles_css(self):
        for page in PAGES:
            with self.subTest(page.relative_to(ROOT).as_posix()):
                styles = "".join(re.findall(r"<style\b[^>]*>(.*?)</style>", page.read_text(encoding="utf-8"), re.S))
                self.assertNotRegex(styles, r"\.(btn|button)\b")
        self.assertRegex((ROOT / "404.html").read_text(encoding="utf-8"), r'<a class="btn\b[^"]*" href="/">')

    def test_unselected_language_button_has_a_visible_fill(self):
        css = (ROOT / "styles.css").read_text(encoding="utf-8")
        body = re.search(r"\.lang-switch button \{([^}]*)\}", css).group(1)
        alpha = re.search(r"background:\s*rgba\(255, 255, 255, ([\d.]+)\)", body)
        self.assertTrue(alpha, body)
        self.assertGreaterEqual(float(alpha.group(1)), 0.1)

    # styles.css / app.js are cached for hours: every page must ask for the same version.
    def test_one_cache_buster_per_asset(self):
        for asset in ("styles.css", "app.js"):
            seen = {v for p in PAGES for v in re.findall(rf"/{re.escape(asset)}(\?v=\d+)?\"", p.read_text(encoding="utf-8"))}
            self.assertEqual(len(seen), 1, f"{asset}: {seen}")

    # KNOWN BUG (2026-12-21): six posts carry data-title-*="... &amp;mdash; ...", so lang.js puts a
    # literal "&mdash;" in the tab title. Fix the attributes, then drop this decorator.
    @unittest.expectedFailure
    def test_language_titles_are_not_double_escaped(self):
        bad = [f"{p.name} {k}" for p, d in I18N.items() for k, v in d.root.items()
               if k.startswith("data-title-") and re.search(r"&#?\w+;", v)]
        self.assertEqual(bad, [])


if __name__ == "__main__":
    unittest.main()
