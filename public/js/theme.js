const THEME_KEY = "ecolens_theme_v1";

export function getTheme() {
  const saved = window.localStorage.getItem(THEME_KEY);
  return saved === "light" ? "light" : "dark";
}

export function applyTheme(theme) {
  const clean = theme === "light" ? "light" : "dark";
  document.documentElement.dataset.theme = clean;
  window.localStorage.setItem(THEME_KEY, clean);

  const btn = document.getElementById("btn-theme-toggle");
  if (btn) {
    btn.textContent = clean === "dark" ? "☀ Light" : "☾ Dark";
    btn.title = clean === "dark" ? "Switch to Light Mode" : "Switch to Dark Mode";
    btn.setAttribute("aria-pressed", String(clean === "light"));
  }
  return clean;
}

export function initThemeToggle(onChange) {
  applyTheme(getTheme());
  const btn = document.getElementById("btn-theme-toggle");
  btn?.addEventListener("click", () => {
    const next = getTheme() === "dark" ? "light" : "dark";
    applyTheme(next);
    if (typeof onChange === "function") onChange(next);
  });
}
