#!/usr/bin/env python3
"""Fixtures for .github/dawn-gate/check.py and chrome/check_chrome.py: a gate that stops failing is a silent leak.

Run: python3 lint/test_dawn_gate.py   (offline; the chrome component is stubbed, needs node)
"""
import contextlib, io, pathlib, runpy, subprocess, sys, tempfile, unittest
from unittest import mock

ROOT = pathlib.Path(__file__).resolve().parent.parent
GATE = ROOT / ".github" / "dawn-gate" / "check.py"


def gate(*files):
    with tempfile.TemporaryDirectory() as t:
        for f in files:
            p = pathlib.Path(t) / f
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text("x")
        r = subprocess.run([sys.executable, str(GATE), t], capture_output=True, text=True)
        return r.returncode, r.stdout


class DawnGate(unittest.TestCase):
    def test_public_files_pass(self):
        code, out = gate("index.html", "README.md", "chrome/README.zh.md", "LICENSE.md", "NOTICE.md",
                         "docs/shared-resources.md", ".env.example", ".well-known/security.txt", ".github/x.yml")
        self.assertEqual(code, 0, out)

    def test_each_leak_fails(self):
        for f, why in [(".planning/a.txt", "banned directory"), ("blog/plans/a.txt", "banned directory"),
                       (".claude/settings.json", "dotfile directory"), ("AUDIT.md", "internal markdown"),
                       ("docs/NOTES.MD", "internal markdown"), (".env", "secret-pattern"),
                       (".env.production", "secret-pattern"), ("a/server.pem", "secret-pattern"),
                       ("tls.KEY", "secret-pattern"), ("client_secret.json", "secret-pattern"),
                       ("credentials.json", "secret-pattern")]:
            with self.subTest(f):
                code, out = gate("index.html", f)
                self.assertEqual(code, 1, out)
                self.assertIn(why, out)


class NoInternalMarkdownRuling(unittest.TestCase):
    """Hector's ruling 2026-11-19 (commit 96ec538, AUDIT.md removed): no internal markdown in a Dawn repo tree.

    Recorded here, not in .planning/rulings.md: the ruling itself bans .planning/ from this repo.
    DawnGate above proves the gate catches a leak; these prove the gate runs and the committed tree obeys it.
    """

    def test_tracked_tree_is_clean(self):
        files = subprocess.run(["git", "ls-files", "-z"], cwd=ROOT, capture_output=True, text=True,
                               check=True).stdout.split("\0")[:-1]
        self.assertIn("index.html", files)
        code, out = gate(*files)
        self.assertEqual(code, 0, out)

    def test_ci_runs_gate_on_every_push_and_pr(self):
        yml = (ROOT / ".github" / "workflows" / "dawn-gate.yml").read_text()
        self.assertRegex(yml, r"(?m)^on:\n  push:\n  pull_request:\n(?! )")  # no branch/path filter
        self.assertRegex(yml, r"(?m)^        run: python3 \.github/dawn-gate/check\.py \.$")
        self.assertNotRegex(yml, r"(?m)^\s*(- )?(if|continue-on-error):")

    def test_pre_push_hook_blocks_on_gate(self):
        hook = (ROOT / ".githooks" / "pre-push").read_text()
        self.assertRegex(hook, r'(?m)^python3 "\$root/\.github/dawn-gate/check\.py" "\$root" \|\| exit 1$')

    def test_allowlist_is_pinned(self):
        """Widening an exemption lets internal files through while every other test stays green.

        A new exemption needs Hector's OK; then update the value here in the same commit.
        """
        cfg = runpy.run_path(str(GATE))
        self.assertEqual(cfg["EXTRA_ALLOWED_MD"], ["shared-resources.md"])
        self.assertEqual(cfg["KEEP_PREFIXES"], [])
        self.assertEqual(cfg["ALLOWED_DOTDIRS"], {".git", ".github", ".githooks", ".well-known"})
        self.assertEqual(cfg["BANNED_DIRS"], {".planning", "plans"})

    def test_ci_runs_these_tests(self):
        yml = (ROOT / ".github" / "workflows" / "dawn-gate.yml").read_text()
        self.assertRegex(yml, r"(?m)^        run: python3 lint/test_dawn_gate\.py$")


class ChromeCheck(unittest.TestCase):
    """check_chrome.py exits non-zero unless the component ran AND said OK."""

    def run_with(self, js):
        with mock.patch("urllib.request.urlopen", return_value=io.BytesIO(js.encode())), \
                contextlib.redirect_stdout(io.StringIO()), self.assertRaises(SystemExit) as cm:
            runpy.run_path(str(ROOT / "chrome" / "check_chrome.py"))
        return cm.exception.code

    def test_ok_passes(self):
        self.assertEqual(self.run_with('console.log("dawn-chrome: OK")'), 0)

    def test_silent_component_fails(self):
        self.assertEqual(self.run_with(""), 1)

    def test_component_failure_propagates(self):
        self.assertEqual(self.run_with('console.log("dawn-chrome: OK"); process.exit(3)'), 3)


if __name__ == "__main__":
    unittest.main()
