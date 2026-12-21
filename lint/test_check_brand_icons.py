#!/usr/bin/env python3
"""Fixtures for lint/check_brand_icons.py — seeded breakages must FAIL, the Simple Icons mark PASSES.

Run: python3 lint/test_check_brand_icons.py   (exit 0 = all fixtures behave)
Also runs the real repo check, so passing fixtures with a broken site still fails.
"""
import pathlib, re, sys, unittest

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import check_brand_icons as cb  # noqa: E402

# The live Simple Icons path, read back from the site itself (index.html footer).
SI_D = re.search(r'href="https://github\.com/hectorchanht"[^>]*><svg[^>]*><path d="([^"]+)"',
                 (HERE.parent / "index.html").read_text()).group(1)
FEATHER_D = "M9 19c-5 1.5-5-2.5-7-3m14 6v-3.87a3.37 3.37 0 0 0-.94-2.61c3.14-.35 6.44-1.54 6.44-7A5.44 5.44 0 0 0 20 4.77"


def link(svg_attrs, d, href="https://github.com/hectorchanht/x"):
    return f'<a class="icon-link" href="{href}"><svg {svg_attrs}><path d="{d}"/></svg></a>'


class Fixtures(unittest.TestCase):
    def test_simple_icons_mark_passes(self):
        bad, n = cb.check_html(link('viewBox="0 0 24 24" fill="currentColor" aria-hidden="true"', SI_D))
        self.assertEqual((bad, n), ([], 1))

    def test_feather_stroke_mark_fails(self):
        bad, _ = cb.check_html(link('viewBox="0 0 24 24" fill="none" stroke="currentColor"', FEATHER_D))
        self.assertEqual(len(bad), 1)
        self.assertIn("not the Simple Icons", bad[0])

    def test_reshaped_path_fails(self):
        bad, _ = cb.check_html(link('fill="currentColor"', SI_D.replace("12 .297", "12 .3", 1)))
        self.assertEqual(len(bad), 1)

    def test_right_path_but_stroked_fails(self):
        bad, _ = cb.check_html(link('fill="currentColor" stroke="currentColor" stroke-width="2"', SI_D))
        self.assertEqual(len(bad), 1)
        self.assertIn("no stroke", bad[0])

    def test_extra_path_fails(self):
        html = f'<a href="https://github.com/x"><svg fill="currentColor"><path d="{SI_D}"/><path d="M0 0h1"/></svg></a>'
        self.assertEqual(len(cb.check_html(html)[0]), 1)

    def test_non_github_links_ignored(self):
        self.assertEqual(cb.check_html(link('fill="none"', FEATHER_D, href="https://example.com")), ([], 0))

    def test_arrow_beside_link_text_ignored(self):
        html = ('<a href="https://github.com/hectorchanht">@hectorchanht <svg viewBox="0 0 16 16">'
                '<path d="M4 12 12 4M6 4h6v6" stroke="currentColor"/></svg></a>')
        self.assertEqual(cb.check_html(html), ([], 0))

    def test_missing_registry_fails(self):
        import tempfile
        with tempfile.TemporaryDirectory() as t:
            root = pathlib.Path(t)
            (root / "index.html").write_text(link('fill="currentColor"', SI_D))
            self.assertEqual(cb.main(root), 1)
            (root / "docs").mkdir()
            (root / "docs" / "shared-resources.md").write_text("- simple-icons v16.41.0 (CC0)\n")
            self.assertEqual(cb.main(root), 0)

    def test_real_repo_passes(self):
        self.assertEqual(cb.main(HERE.parent), 0)


if __name__ == "__main__":
    unittest.main()
