#!/usr/bin/env python3
"""Static checks on the shipped pages: local links, assets, #fragments, sitemap, manifest, language blocks.

Run: python3 lint/test_site_integrity.py   (offline)
"""
import json, pathlib, re, struct, sys, unittest, urllib.parse, zlib
import xml.etree.ElementTree as ET
from html.parser import HTMLParser

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "lint"))
import make_app_icons  # noqa: E402
from png_codec import decode_png, encode_png  # noqa: E402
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
        self.assertRegex(body, r"background:\s*var\(--fill\)")
        fills = re.findall(r"--fill:\s*rgba\([^)]*,\s*([\d.]+)\)", css)
        self.assertEqual(len(fills), 2, "one --fill per theme")
        self.assertGreaterEqual(min(map(float, fills)), 0.1)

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

    # conv-686/687: launchers cut the icon into a circle. Black runs to the edge with no square tile on it, and
    # all of the picture lies inside the crop circle (46% of the width; 40% for the maskable safe zone).
    def test_icons_survive_a_circle_crop(self):
        for icon in json.loads((ROOT / "site.webmanifest").read_text())["icons"]:
            name = urllib.parse.urlsplit(icon["src"]).path.lstrip("/")
            limit = 0.4 if "maskable" in icon.get("purpose", "") else 0.46
            with self.subTest(name):
                w, h, px = decode_png((ROOT / name).read_bytes())
                art = [(i % w, i // w) for i, p in enumerate(px) if max(p[:3]) > 3]
                reach = max(((x - (w - 1) / 2) ** 2 + (y - (h - 1) / 2) ** 2) ** 0.5 for x, y in art) / w
                self.assertLessEqual(reach, limit, "a circle crop cuts the picture")
                xs, ys = [x for x, _ in art], [y for _, y in art]
                fill = len(art) / ((max(xs) - min(xs) + 1) * (max(ys) - min(ys) + 1))
                self.assertLess(fill, 0.85, "the picture is a square tile on the field")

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
        for asset in ("styles.css", "app.js", "theme.js"):
            seen = {v for p in PAGES for v in re.findall(rf"/{re.escape(asset)}(\?v=\d+)?\"", p.read_text(encoding="utf-8"))}
            self.assertEqual(len(seen), 1, f"{asset}: {seen}")

    # KNOWN BUG (2026-12-21): six posts carry data-title-*="... &amp;mdash; ...", so lang.js puts a
    # literal "&mdash;" in the tab title. Fix the attributes, then drop this decorator.
    @unittest.expectedFailure
    def test_language_titles_are_not_double_escaped(self):
        bad = [f"{p.name} {k}" for p, d in I18N.items() for k, v in d.root.items()
               if k.startswith("data-title-") and re.search(r"&#?\w+;", v)]
        self.assertEqual(bad, [])

    # Drift sweep 2026-12-29. Every page inlines the one shared analytics module, so an edit to one copy is a fork.
    def test_inlined_analytics_module_is_one_copy(self):
        copies = {p.relative_to(ROOT).as_posix(): m.group(0) for p in PAGES
                  if (m := re.search(r"/\* Dawn Game Analytics.*?</script>", p.read_text(encoding="utf-8"), re.S))}
        self.assertIn("index.html", copies)
        self.assertEqual(len(set(copies.values())), 1, sorted(copies))

    # KNOWN DRIFT (2026-12-29): the privacy page was last updated 2026-10-29, before PostHog was added (ebde7e4),
    # and names Cloudflare only. Update its text, then drop this decorator.
    @unittest.expectedFailure
    def test_privacy_page_names_every_analytics_service(self):
        code = "".join(p.read_text(encoding="utf-8") for p in PAGES)
        services = {"Cloudflare": "static.cloudflareinsights.com", "PostHog": ".i.posthog.com"}
        shown = re.sub(r"<(script|style)\b.*?</\1>|<!--.*?-->|<[^>]+>", " ",
                       (ROOT / "privacy.html").read_text(encoding="utf-8"), flags=re.S)
        self.assertEqual([n for n, host in services.items() if host in code and n not in shown], [])

    # KNOWN DRIFT (2026-12-29): app.js still looks up the menu of the header that the shared chrome replaced
    # (5531352), so its menu and active-section code never runs. Remove or re-point it, then drop this decorator.
    @unittest.expectedFailure
    def test_ids_used_by_app_js_exist_on_a_page(self):
        wanted = set(re.findall(r'getElementById\("([^"]+)"\)', (ROOT / "app.js").read_text(encoding="utf-8")))
        self.assertIn("nav", wanted)
        self.assertEqual(wanted - set().union(*(d.ids for d in PARSED.values())), set())

    # Coverage pass 2026-12-29: search engines and link previews. A copied post keeps the old canonical, a stray noindex hides a page.
    def test_sitemap_pages_have_their_own_search_and_preview_tags(self):
        ns = "{http://www.sitemaps.org/schemas/sitemap/0.9}"
        titles = []
        for url in [e.text for e in ET.parse(ROOT / "sitemap.xml").iter(ns + "loc")]:
            with self.subTest(url):
                html = local(url, ROOT / "index.html")[0].read_text(encoding="utf-8")
                head = html.split("</head>")[0]
                metas = [dict(re.findall(r'([\w:-]+)="([^"]*)"', m)) for m in re.findall(r"<meta\b[^>]*>", head)]
                meta = {m.get("name") or m.get("property"): m.get("content") for m in metas}
                self.assertEqual(re.findall(r'<link rel="canonical" href="([^"]*)"', head), [url])
                self.assertEqual(meta.get("og:url"), url)
                self.assertNotIn("noindex", meta.get("robots", ""))
                for k in ("description", "og:title", "og:description", "og:image", "twitter:card"):
                    self.assertTrue(meta.get(k), k)
                titles.append(re.search(r"<title>([^<]+)</title>", head).group(1))
        self.assertEqual(len(titles), len(set(titles)), titles)

    def test_console_and_404_stay_out_of_search(self):
        for name in ("admin/index.html", "404.html"):
            self.assertRegex((ROOT / name).read_text(encoding="utf-8"), r'<meta name="robots" content="noindex')

    def test_robots_txt_allows_the_site_and_names_the_sitemap(self):
        lines = (ROOT / "robots.txt").read_text().split("\n")
        self.assertIn(f"Sitemap: {ORIGIN}/sitemap.xml", lines)
        self.assertEqual([x for x in lines if re.match(r"disallow:\s*\S", x, re.I)], [])

    def test_home_structured_data_parses(self):
        blocks = re.findall(r'<script type="application/ld\+json">(.*?)</script>', (ROOT / "index.html").read_text(encoding="utf-8"), re.S)
        self.assertEqual([json.loads(b)["url"] for b in blocks], [ORIGIN + "/"])

    def test_blog_index_links_every_post(self):
        index = ROOT / "blog" / "index.html"
        linked = {hit[0] for u in PARSED[index].urls if (hit := local(u, index))}
        self.assertEqual({p.name for p in ROOT.glob("blog/*.html")} - {p.name for p in linked} - {"index.html"}, set())

    def test_pages_load_the_scripts_they_depend_on(self):
        for page in PAGES:
            rel, html = page.relative_to(ROOT).as_posix(), page.read_text(encoding="utf-8")
            with self.subTest(rel):
                if page in I18N:
                    self.assertRegex(html, r'<script src="/blog/lang\.js[^"]*"')
                if re.search(r'class="[^"]*\breveal\b', html):  # .reveal is invisible until app.js runs
                    self.assertRegex(html, r'<script src="/app\.js[^"]*"')
                self.assertEqual("DA.init(" in html, rel != "admin/index.html", "analytics on every page but the console")

    # Second coverage pass 2026-12-29. app.js animates to data-count, so a number edited in one place only shows two values.
    def test_home_counters_end_on_the_number_in_the_page(self):
        found = re.findall(r'class="num" data-count="(\d+)">([^<]*)<', (ROOT / "index.html").read_text(encoding="utf-8"))
        self.assertTrue(found)
        self.assertEqual([(c, t) for c, t in found if t.replace(",", "") != c], [])

    # KNOWN BUG (2026-12-29): the analytics comment promises an "opt-out in footer/settings", but no page has a control that
    # calls DA.setOptOut, so a visitor cannot use it. Add one, then drop this decorator.
    @unittest.expectedFailure
    def test_a_visitor_can_reach_the_analytics_opt_out(self):
        code = [p.read_text(encoding="utf-8") for p in PAGES] + [f.read_text(encoding="utf-8") for f in (ROOT / "app.js", ROOT / "blog/lang.js")]
        calls = [c for text in code for c in re.findall(r"DA\.setOptOut\((?!true/false\))", text)]
        self.assertNotEqual(calls, [])

    # The 512 px icons use the same render() and take 15 s or more each, so only the small one is rebuilt here.
    def test_shipped_icon_is_what_the_icon_script_builds(self):
        name = "icon-192.png"
        built = make_app_icons.render(decode_png((ROOT / "assets/avatar.png").read_bytes()), *make_app_icons.ICONS[name])
        self.assertTrue(decode_png(built) == decode_png((ROOT / "assets" / name).read_bytes()), "run lint/make_app_icons.py")


class PngCodec(unittest.TestCase):
    """The icon checks above trust this reader, so a wrong decode would pass or fail them for the wrong reason."""

    @staticmethod
    def png(w, h, ctype, raw, depth=8, interlace=0):
        chunk = lambda k, d: struct.pack(">I", len(d)) + k + d + struct.pack(">I", zlib.crc32(k + d))
        z = zlib.compress(raw)
        return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, depth, ctype, 0, 0, interlace))
                + chunk(b"IDAT", z[:5]) + chunk(b"IDAT", z[5:]) + chunk(b"IEND", b""))

    def test_every_row_filter_decodes(self):
        first, second = [(10, 20, 30, 255), (40, 60, 80, 128)], [(15, 18, 200, 0), (90, 61, 7, 255)]
        # second row as deltas, worked out by hand from the PNG spec for each filter type
        rows = {0: [15, 18, 200, 0, 90, 61, 7, 255], 1: [15, 18, 200, 0, 75, 43, 63, 255],
                2: [5, 254, 170, 1, 50, 1, 183, 127], 3: [10, 8, 185, 129, 63, 22, 123, 191],
                4: [5, 254, 170, 1, 50, 1, 63, 255]}
        for f, row in rows.items():
            with self.subTest(filter=f):
                raw = bytes([0, *first[0], *first[1], f, *row])
                self.assertEqual(decode_png(self.png(2, 2, 6, raw)), (2, 2, first + second))

    def test_rgb_round_trip_is_opaque(self):
        px = [(1, 2, 3), (255, 0, 9), (4, 5, 6), (7, 8, 250), (0, 0, 0), (9, 9, 9)]
        self.assertEqual(decode_png(encode_png(3, 2, px)), (3, 2, [(*p, 255) for p in px]))

    def test_unsupported_formats_are_refused(self):
        for over in ({"depth": 16}, {"interlace": 1}, {"ctype": 3}):
            with self.subTest(over), self.assertRaises(AssertionError):
                decode_png(self.png(**{"w": 1, "h": 1, "ctype": 6, "raw": bytes(5), **over}))


if __name__ == "__main__":
    unittest.main()
