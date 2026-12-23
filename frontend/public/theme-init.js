// Sets the theme before first paint so dark mode never flashes white. Same rule as src/stores/themeStore.ts.
// A file, not an inline script: production's Content-Security-Policy is script-src 'self'.
(function () {
  var t = null;
  try {
    t = localStorage.getItem("repogpt-theme");
  } catch {
    // Storage is blocked: use the system theme.
  }
  if (t !== "light" && t !== "dark") {
    t = window.matchMedia && window.matchMedia("(prefers-color-scheme: dark)").matches ? "dark" : "light";
  }
  document.documentElement.dataset.theme = t;
})();
