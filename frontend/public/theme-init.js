// Keep key and theme-color hex values in parity with `src/shared/context/theme-context.ts` and `src/index.css`.
(function initTheme() {
  var pref = "system";
  try {
    var stored = window.localStorage.getItem("el-chanchito:theme");
    if (stored === "light" || stored === "dark" || stored === "system") {
      pref = stored;
    }
  } catch {
    // Ignore storage errors (e.g. restricted private mode); fall back to OS preference.
  }

  var isDark =
    pref === "dark" ||
    (pref === "system" &&
      typeof window.matchMedia === "function" &&
      window.matchMedia("(prefers-color-scheme: dark)").matches);

  document.documentElement.classList.toggle("dark", isDark);

  var themeColorMeta = document.querySelector('meta[name="theme-color"]');
  if (themeColorMeta) {
    themeColorMeta.setAttribute("content", isDark ? "#110f10" : "#ffe0eb");
  }

  var colorSchemeMeta = document.querySelector('meta[name="color-scheme"]');
  if (colorSchemeMeta) {
    colorSchemeMeta.setAttribute("content", isDark ? "dark" : "light");
  }
})();
