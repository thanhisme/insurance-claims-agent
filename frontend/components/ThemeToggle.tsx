"use client";

import { chooseTheme, useThemeChoice } from "@/lib/theme";
import type { ThemeChoice } from "@/lib/themeScript";

const THEMES: { id: ThemeChoice; label: string; icon: React.ReactNode }[] = [
  {
    id: "light",
    label: "Light",
    icon: (
      <>
        <circle cx="12" cy="12" r="4" fill="currentColor" />
        <path d="M12 2.5v2M12 19.5v2M2.5 12h2M19.5 12h2M5.3 5.3l1.4 1.4M17.3 17.3l1.4 1.4M5.3 18.7l1.4-1.4M17.3 6.7l1.4-1.4" />
      </>
    ),
  },
  { id: "dark", label: "Dark", icon: <path d="M20.5 14.5A8.5 8.5 0 0 1 9.5 3.5a8.5 8.5 0 1 0 11 11Z" fill="currentColor" /> },
  {
    id: "system",
    label: "System",
    icon: (
      <>
        <rect x="3" y="4" width="18" height="12.5" rx="2" />
        <path d="M9 20.5h6M12 16.5v4" />
      </>
    ),
  },
];

/** The colour theme as one segmented control; the chosen segment is raised. */
export function ThemeToggle() {
  const theme = useThemeChoice();
  return (
    <div role="group" aria-label="Theme" className="grid grid-cols-3 gap-1 rounded-xl bg-zinc-100 p-1 dark:bg-zinc-800">
      {THEMES.map((item) => (
        <button
          key={item.id}
          className={`flex cursor-pointer items-center justify-center gap-1.5 rounded-lg py-1.5 text-xs font-medium ${
            theme === item.id
              ? "bg-white text-zinc-900 shadow-sm dark:bg-zinc-600 dark:text-white"
              : "text-zinc-500 hover:text-zinc-900 dark:text-zinc-400 dark:hover:text-zinc-100"
          }`}
          aria-pressed={theme === item.id}
          onClick={() => chooseTheme(item.id)}
        >
          <svg viewBox="0 0 24 24" className="size-3.5" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
            {item.icon}
          </svg>
          {item.label}
        </button>
      ))}
    </div>
  );
}
