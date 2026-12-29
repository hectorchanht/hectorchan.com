#!/usr/bin/env python3
"""Fixtures for .github/dawn-gate/check.py and chrome/check_chrome.py: a gate that stops failing is a silent leak.

Run: python3 lint/test_dawn_gate.py   (offline; the chrome component is stubbed, needs node)
"""
import ast, contextlib, io, os, pathlib, runpy, shutil, subprocess, sys, tempfile, unittest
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
    Ruling entry: "near-miss names fail the gate" (commit 846026d) -> test_near_miss_names_fail.
    Ruling entry: "pre-push hook blocks a leak" (commit abf505b) -> test_pre_push_hook_really_blocks_a_leak.
    Ruling entry: "tracked markdown set is pinned" (commit 2b13858) -> test_tracked_markdown_is_the_known_public_set.
    Ruling entry: "no markdown under another extension" (commit fbefee7) -> test_no_markdown_under_another_extension.
    """

    def test_tracked_tree_is_clean(self):
        files = subprocess.run(["git", "ls-files", "-z"], cwd=ROOT, capture_output=True, text=True,
                               check=True).stdout.split("\0")[:-1]
        self.assertIn("index.html", files)
        code, out = gate(*files)
        self.assertEqual(code, 0, out)

    def test_no_markdown_under_another_extension(self):
        """The gate only reads `.md`, so AUDIT.markdown or PLAN.mdx passes it: the ruling bans those too."""
        files = subprocess.run(["git", "ls-files", "-z"], cwd=ROOT, capture_output=True, text=True,
                               check=True).stdout.split("\0")[:-1]
        self.assertIn("index.html", files)
        other = (".markdown", ".mdown", ".mkdn", ".mkd", ".mdwn", ".mdx", ".mdc", ".rmd", ".qmd")
        self.assertEqual([f for f in files if f.lower().endswith(other)], [])

    def test_tracked_markdown_is_the_known_public_set(self):
        """The gate passes any README-*, README.* or LICENSE-* name, so README-AUDIT.md would leak with it green.

        Adding a public markdown file: check it holds nothing internal, then list it here in the same commit.
        """
        files = subprocess.run(["git", "ls-files", "-z"], cwd=ROOT, capture_output=True, text=True,
                               check=True).stdout.split("\0")[:-1]
        self.assertEqual({f for f in files if f.lower().endswith(".md")},
                         {"README.md", "README.en.md", "chrome/README.md", "docs/shared-resources.md"})

    def test_ci_runs_gate_on_every_push_and_pr(self):
        yml = (ROOT / ".github" / "workflows" / "dawn-gate.yml").read_text()
        self.assertRegex(yml, r"(?m)^on:\n  push:\n  pull_request:\n(?! )")  # no branch/path filter
        self.assertRegex(yml, r"(?m)^        run: python3 \.github/dawn-gate/check\.py \.$")
        self.assertNotRegex(yml, r"(?m)^\s*(- )?(if|continue-on-error):")

    def test_pre_push_hook_blocks_on_gate(self):
        hook = (ROOT / ".githooks" / "pre-push").read_text()
        self.assertRegex(hook, r'(?m)^python3 "\$root/\.github/dawn-gate/check\.py" "\$root" \|\| exit 1$')

    def test_pre_push_hook_really_blocks_a_leak(self):
        """Runs the hook: an early `exit 0` or a lost executable bit keeps the gate line above but lets a leak out."""
        env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}  # set when run from a git hook
        with tempfile.TemporaryDirectory() as t:
            root = pathlib.Path(t)
            subprocess.run(["git", "init", "-q", t], env=env, check=True)
            for f in (".githooks/pre-push", ".github/dawn-gate/check.py"):
                (root / f).parent.mkdir(parents=True)
                shutil.copy(ROOT / f, root / f)
            (root / "lint").mkdir()
            for f in ("check_brand_icons.py", "check_projects.py"):  # the hook's other checks: always pass here
                (root / "lint" / f).write_text("")

            def push():
                r = subprocess.run([str(root / ".githooks" / "pre-push")], cwd=t, env=env, capture_output=True, text=True)
                return r.returncode, r.stdout + r.stderr

            code, out = push()
            self.assertEqual(code, 0, out)
            (root / "AUDIT.md").write_text("x")
            code, out = push()
            self.assertEqual(code, 1, out)
            self.assertIn("internal markdown: AUDIT.md", out)

    def test_allowlist_is_pinned(self):
        """Widening an exemption lets internal files through while every other test stays green.

        A new exemption needs Hector's OK; then update the value here in the same commit.
        """
        cfg = runpy.run_path(str(GATE))
        self.assertEqual(cfg["EXTRA_ALLOWED_MD"], ["shared-resources.md"])
        self.assertEqual(cfg["KEEP_PREFIXES"], [])
        self.assertEqual(cfg["ALLOWED_DOTDIRS"], {".git", ".github", ".githooks", ".well-known"})
        self.assertEqual(cfg["BANNED_DIRS"], {".planning", "plans"})

    def test_name_exemptions_are_pinned(self):
        """The exemptions written inside md_allowed() and SECRET_EXEMPT, same rule as the allowlist above."""
        self.assertEqual(runpy.run_path(str(GATE))["SECRET_EXEMPT"], {".env.example", ".env.sample", ".env.template"})
        fn = next(n for n in ast.parse(GATE.read_text()).body
                  if isinstance(n, ast.FunctionDef) and n.name == "md_allowed")
        names = {n.value for n in ast.walk(fn) if isinstance(n, ast.Constant) and isinstance(n.value, str)}
        self.assertEqual(names - {".md", "/"}, {"README", "README.", "README-", "README_", "LICENSE", "LICENCE",
                                                "NOTICE", "LICENSE-", "LICENCE-"})
        for f in ("CLAUDE.md", "AGENTS.md", "PLAN.md", "HANDOFF.md", "docs/rulings.md"):
            with self.subTest(f):
                self.assertEqual(gate(f)[0], 1)

    def test_near_miss_names_fail(self):
        """Loosening how a pinned name is matched (prefix, substring, whole path) leaks files with no new name to pin."""
        for f in ("READMENOTES.md", "INTERNAL-README.md", "README/PLAN.md", "LICENSENOTES.md", "LICENCENOTES.md",
                  "NOTICE-INTERNAL.md", "LICENSE/PLAN.md", "NOTICE/PLAN.md", "internal-shared-resources.md",
                  "shared-resources.md/PLAN.md"):
            with self.subTest(f):
                code, out = gate(f)
                self.assertEqual(code, 1, out)
                self.assertIn("internal markdown: " + f, out)

    def test_no_tracked_directory_is_skipped(self):
        files = subprocess.run(["git", "ls-files", "-z"], cwd=ROOT, capture_output=True, text=True,
                               check=True).stdout.split("\0")[:-1]
        leaks = {(d / "AUDIT.md").as_posix() for f in files for d in pathlib.PurePosixPath(f).parents}
        out = gate(*leaks)[1]
        self.assertEqual({l[len("  - internal markdown: "):] for l in out.splitlines()
                          if l.startswith("  - internal markdown: ")}, leaks)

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
