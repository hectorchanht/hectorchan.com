#!/usr/bin/env python3
"""Fixtures for lint/check_projects.py — each seeded breakage must FAIL, compliant pages PASS.

Run: python3 lint/test_check_projects.py   (exit 0 = all fixtures behave)
Also runs the real repo check once, so a fixture pass with a broken site still fails.
"""
import copy, pathlib, subprocess, sys, unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import check_projects as cp  # noqa: E402

REG = {
    "subdomainZone": "hectorchan.com",
    "projects": [
        {"slug": "openmusic", "name": "OpenMusic", "repo": "hectorchanht/openmusic", "customDomain": "openmusic.lol"},
        {"slug": "openq", "name": "OpenQ", "repo": "hectorchanht/openq", "customDomain": None,
         "subdomain": "openq.hectorchan.com", "noCustomDomain": "no domain of its own"},
    ],
}


def card(title, href, extra=""):
    return (f'<article class="app-card reveal"><h3><a href="{href}">{title}</a></h3>{extra}'
            f'<div class="card-links"><a class="icon-link" href="{href}" title="Visit {href.split("//")[-1]}"></a></div></article>')


GOOD = card("OpenMusic", "https://openmusic.lol") + card("OpenQ", "https://openq.hectorchan.com")


def codes(html, reg=REG):
    return sorted({e.split()[0] for e in cp.lint_html(html, reg, "fixture")})


class Fixtures(unittest.TestCase):
    def test_compliant_passes(self):
        self.assertEqual(cp.lint_html(GOOD, REG, "fixture"), [])

    def test_subdomain_link_for_custom_domain_trips(self):
        html = card("OpenMusic", "https://openmusic.hectorchan.com") + card("OpenQ", "https://openq.hectorchan.com")
        self.assertEqual(codes(html), ["P3", "P4", "P6"])

    def test_subdomain_display_text_trips(self):
        html = card("OpenMusic", "https://openmusic.lol", "<p>Try it at openmusic.hectorchan.com</p>") + card("OpenQ", "https://openq.hectorchan.com")
        self.assertIn("P3", codes(html))

    def test_any_hectorchan_subdomain_in_custom_domain_card_trips(self):
        html = card("OpenMusic", "https://openmusic.lol", '<a href="https://music.hectorchan.com/x">old</a>') + card("OpenQ", "https://openq.hectorchan.com")
        self.assertEqual(codes(html), ["P3"])

    def test_unregistered_card_trips(self):
        self.assertEqual(codes(GOOD + card("NewThing", "https://newthing.hectorchan.com")), ["P1"])

    def test_registry_project_without_card_trips(self):
        self.assertEqual(codes(card("OpenMusic", "https://openmusic.lol")), ["P5"])

    def test_no_custom_domain_must_be_explicit(self):
        reg = copy.deepcopy(REG)
        del reg["projects"][1]["noCustomDomain"]
        self.assertEqual(codes(GOOD, reg), ["P2"])
        reg = copy.deepcopy(REG)
        del reg["projects"][1]["customDomain"]
        self.assertEqual(codes(GOOD, reg), ["P2"])

    def test_registered_subdomain_must_be_the_one_linked(self):
        html = card("OpenMusic", "https://openmusic.lol") + card("OpenQ", "https://q.hectorchan.com")
        self.assertEqual(codes(html), ["P4"])

    def test_custom_domain_cannot_be_a_hectorchan_subdomain(self):
        reg = copy.deepcopy(REG)
        reg["projects"][0]["customDomain"] = "openmusic.hectorchan.com"
        self.assertEqual(codes(card("OpenMusic", "https://openmusic.hectorchan.com") + card("OpenQ", "https://openq.hectorchan.com"), reg), ["P2"])

    def test_hosts_compared_exactly_not_by_substring(self):
        # lookalikes are not hectorchan.com subdomains; www. of the custom domain is fine
        html = card("OpenMusic", "https://www.openmusic.lol", "<p>nothectorchan.com openmusic.hectorchan.com.example.org</p>") + card("OpenQ", "https://openq.hectorchan.com")
        self.assertEqual(cp.lint_html(html, REG, "fixture"), [])

    def test_page_with_no_cards_never_passes_silently(self):
        self.assertEqual(codes("<p>nothing</p>"), ["P1"])

    def test_page_wide_mention_elsewhere_trips(self):
        self.assertEqual([e.split()[0] for e in cp.check_page_wide('<a href="https://openmusic.hectorchan.com/x">x</a>', REG, "blog/x.html")], ["P6"])

    def test_real_repo_passes(self):
        r = subprocess.run([sys.executable, str(pathlib.Path(cp.__file__)), ], capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("projects: OK", r.stdout)


if __name__ == "__main__":
    unittest.main(verbosity=1)
