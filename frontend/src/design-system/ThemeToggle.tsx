import { Sun, Moon } from "lucide-react";
import { useEffect, useState } from "react";
import type { ThemeMode } from "../api/types";

const THEME_STORAGE_KEY = "ecolens_theme";

function readInitialTheme(): ThemeMode {
  const docTheme = document.documentElement.getAttribute("data-theme");
  if (docTheme === "light") return "light";
  try {
    if (window.localStorage.getItem(THEME_STORAGE_KEY) === "light") return "light";
  } catch {
    // Ignore storage access restriction.
  }
  return "dark";
}

export function ThemeToggle({ className = "" }: { className?: string }) {
  const [theme, setTheme] = useState<ThemeMode>(readInitialTheme);

  useEffect(() => {
    document.documentElement.setAttribute("data-theme", theme === "light" ? "light" : "dark");
    try {
      window.localStorage.setItem(THEME_STORAGE_KEY, theme);
    } catch {
      // Ignore storage access restriction.
    }
  }, [theme]);

  const isLight = theme === "light";

  return (
    <button
      type="button"
      onClick={() => setTheme(isLight ? "dark" : "light")}
      aria-label={isLight ? "Switch to Canopy Night dark theme" : "Switch to Botanical Stone light theme"}
      className={`inline-flex h-8 items-center gap-1.5 rounded-lg border border-[var(--border)] bg-[var(--bg-elevated)] px-2.5 text-xs font-medium text-[var(--text-primary)] hover:border-[var(--border-strong)] transition-colors cursor-pointer focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[var(--accent)] ${className}`}
    >
      {isLight ? <Moon className="h-3.5 w-3.5 text-[var(--brand)]" /> : <Sun className="h-3.5 w-3.5 text-[var(--accent)]" />}
      <span>{isLight ? "Dark" : "Light"}</span>
    </button>
  );
}
