#!/usr/bin/env python3
"""Static checks on the shipped pages: local links, assets, #fragments, sitemap, manifest, language blocks.

Run: python3 lint/test_site_integrity.py   (offline)
"""
import json, pathlib, re, unittest, urllib.parse, zlib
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


def decode_png(data):
    """(width, height, [(r, g, b, a)]) of an 8-bit, non-interlaced RGB / RGBA PNG."""
    pos, idat = 8, b""
    while pos < len(data):
        n, kind = int.from_bytes(data[pos:pos + 4], "big"), data[pos + 4:pos + 8]
        if kind == b"IHDR":
            w, h = int.from_bytes(data[pos + 8:pos + 12], "big"), int.from_bytes(data[pos + 12:pos + 16], "big")
            depth, ctype, _, _, interlace = data[pos + 16:pos + 21]
        elif kind == b"IDAT":
            idat += data[pos + 8:pos + 8 + n]
        pos += 12 + n
    assert depth == 8 and ctype in (2, 6) and not interlace, "expected 8-bit non-interlaced RGB(A)"
    c = 3 if ctype == 2 else 4
    raw, prev, px = zlib.decompress(idat), bytearray(w * c), []
    for y in range(h):
        o = y * (w * c + 1)
        f, row = raw[o], bytearray(raw[o + 1:o + 1 + w * c])
        for i in range(w * c):
            a, b, d = (row[i - c] if i >= c else 0), prev[i], (prev[i - c] if i >= c else 0)
            if f == 1: row[i] = (row[i] + a) & 255
            elif f == 2: row[i] = (row[i] + b) & 255
            elif f == 3: row[i] = (row[i] + (a + b) // 2) & 255
            elif f == 4:
                pa, pb, pd = abs(b - d), abs(a - d), abs(a + b - 2 * d)
                row[i] = (row[i] + (a if pa <= pb and pa <= pd else b if pb <= pd else d)) & 255
        px += [(*row[i:i + 3], row[i + 3] if c == 4 else 255) for i in range(0, w * c, c)]
        prev = row
    return w, h, px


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
            png = (ROOT / urllib.parse.urlsplit(icon["src"]).path.lstrip("/")).read_bytes()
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

    # conv-411: installable icons sit on solid black, and the maskable icon has its own file (smaller art, safe zone).
    def test_icons_have_a_black_surround(self):
        icons = json.loads((ROOT / "site.webmanifest").read_text())["icons"]
        path = lambda i: urllib.parse.urlsplit(i["src"]).path.lstrip("/")
        maskable = {path(i) for i in icons if "maskable" in i.get("purpose", "")}
        regular = {path(i) for i in icons if "maskable" not in i.get("purpose", "")}
        self.assertTrue(maskable)
        self.assertEqual(maskable & regular, set(), "maskable icon must be its own file")
        for name in sorted(maskable | regular):
            with self.subTest(name):
                w, h, px = decode_png((ROOT / name).read_bytes())
                band = max(1, round(w * 0.04))
                ring = [px[y * w + x] for y in range(h) for x in range(w)
                        if x < band or y < band or x >= w - band or y >= h - band]
                dark = sum(a == 255 and max(r, g, b) <= 48 for r, g, b, a in ring)
                self.assertGreaterEqual(dark / len(ring), 0.97)

    # conv-459: a highlight keeps the text colour and is marked by an underline only.
    def test_mark_is_underline_only(self):
        css = (ROOT / "styles.css").read_text(encoding="utf-8")
        body = re.search(r"\.prose mark \{([^}]*)\}", css).group(1)
        self.assertRegex(body, r"(?<![-\w])color:\s*inherit")
        self.assertRegex(body, r"background:\s*none")
        self.assertRegex(body, r"text-decoration:\s*underline")

    # conv-409: every page, /admin/ included, carries the shared chrome (chrome/check_chrome.py checks drift on listed pages).
    def test_every_page_has_the_shared_chrome(self):
        listed = {f for g in json.loads((ROOT / "dawn-chrome.json").read_text())["pages"] for f in ROOT.glob(g)}
        self.assertEqual(set(PAGES) - listed, set())
        for page in PAGES:
            with self.subTest(page.relative_to(ROOT).as_posix()):
                html = page.read_text(encoding="utf-8")
                for part in ("header", "footer"):
                    self.assertEqual(html.count(f'data-dawn-chrome="{part}"'), 1)
                    self.assertEqual(len(re.findall(rf"<{part}\b", html)), 1, f"a second <{part}> besides the shared one")

    # conv-509: every page has a filled design-eval entry whose primary action exists on that page.
    def test_every_page_has_a_design_eval(self):
        entries = {e["surface"]: e for e in json.loads((ROOT / "dawn-design-eval.json").read_text())["surfaces"]}
        self.assertEqual(set(entries), {p.relative_to(ROOT).as_posix() for p in PAGES})
        for name, e in entries.items():
            with self.subTest(name):
                self.assertTrue(e["primaryAction"]["label"] and e["primaryAction"]["selector"] and e["userEffort"])
                self.assertRegex(e["evaluated"], r"^\d{4}-\d{2}-\d{2}$")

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
