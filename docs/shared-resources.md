# Shared resources

Third-party assets this site uses, where they come from, and their licence.

- **simple-icons** v16.41.0 (CC0-1.0, https://simpleicons.org) — brand glyphs. The GitHub mark in `index.html` (project cards + footer) is the `icons/github.svg` path copied unchanged (24 viewBox, `fill="currentColor"`). Not vendored as a file; to update, copy the path again from the same package version. Checked by design-lint T31.
- **@dawn-studio/theme** v0.2.0 (Apache-2.0, https://www.npmjs.com/package/@dawn-studio/theme) — the light / dark switch. `dist/index.js` and `LICENSE` copied unchanged to `assets/vendor/dawn-theme-0.2.0/`; `theme.js` binds it, and every page's `<script data-dawn-theme>` is its `themeInitScript()` output. Checked by `lint/test_site_js.mjs`.
- **lucide** v0.544.0 (ISC, https://lucide.dev) — the sun and moon of the theme switch, paths copied unchanged into `dawn-chrome.json`.
