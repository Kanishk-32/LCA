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

export function ThemeToggle({
  className = "",
  onDarkHeader = false,
}: {
  className?: string;
  onDarkHeader?: boolean;
}) {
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

  const surfaceClass = onDarkHeader
    ? "border-white/20 bg-[#101A14]/88 text-[#F3F5EF] hover:border-[#B7E47B]/60"
    : "border-[var(--border)] bg-[var(--bg-elevated)] text-[var(--text-primary)] hover:border-[var(--border-strong)]";

  const iconClass = onDarkHeader
    ? "text-[#B7E47B]"
    : isLight
      ? "text-[var(--brand)]"
      : "text-[var(--accent)]";

  return (
    <button
      type="button"
      onClick={() => setTheme(isLight ? "dark" : "light")}
      title={isLight ? "Theme: Light — switch to Dark" : "Theme: Dark — switch to Light"}
      aria-label={isLight ? "Switch to Canopy Night dark theme" : "Switch to Botanical Stone light theme"}
      className={`inline-flex h-8 items-center gap-1.5 whitespace-nowrap rounded-lg border px-2.5 text-xs font-medium active:translate-y-px transition-[background-color,border-color,color,transform] duration-[var(--motion-fast)] cursor-pointer focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[var(--accent)] ${surfaceClass} ${className}`}
    >
      {isLight ? <Moon className={`h-3.5 w-3.5 ${iconClass}`} /> : <Sun className={`h-3.5 w-3.5 ${iconClass}`} />}
      <span>{isLight ? "Dark" : "Light"}</span>
    </button>
  );
}
