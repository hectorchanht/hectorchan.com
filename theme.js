/* Light / dark switch: @dawn-studio/theme (vendored unchanged), bound to the button in the shared header.
   The first visit is dark; a saved choice wins. The inline script in every <head> is themeInitScript(THEME)
   (lint/test_site_js.mjs fails when a page differs). Page colours live in styles.css only. */
import { applyTheme, nextTheme, parseTheme, readTheme } from "/assets/vendor/dawn-theme-0.2.0/index.js";

export const THEME = { colors: { dark: "#0b0d12", light: "#f7f3ea" } }; // = --bg of each theme

if (typeof document !== "undefined") {
  const btn = document.getElementById("themeBtn");
  if (btn) btn.addEventListener("click", () => applyTheme(nextTheme(readTheme()), THEME));
  // another open tab changed the choice
  window.addEventListener("storage", (e) => {
    if (e.key === "dawn-theme") applyTheme(parseTheme(e.newValue), THEME);
  });
}
