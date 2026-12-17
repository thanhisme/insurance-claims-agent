"use client";

import { useId } from "react";

import { placeUnder } from "@/lib/placeUnder";
import { chooseTheme, useThemeChoice } from "@/lib/theme";
import type { ThemeChoice } from "@/lib/themeScript";

const MENU_WIDTH = 224; // pixels, the same as the w-56 class of the menu
const THEMES: { id: ThemeChoice; label: string }[] = [
  { id: "light", label: "Light" },
  { id: "dark", label: "Dark" },
  { id: "system", label: "System" },
];

/**
 * The header's dropdown: who is signed in, the colour theme and signing out.
 * @param label - the text of the button that opens the menu.
 * @param onSignOut - sign out of this browser; leave out where nobody signed in.
 */
export function UserMenu({ label, onSignOut }: { label: string; onSignOut?: () => void }) {
  const id = useId();
  const theme = useThemeChoice();
  return (
    <>
      <button
        className="btn flex items-center gap-2"
        popoverTarget={id}
        onClick={(event) => placeUnder(event.currentTarget, event.currentTarget.nextElementSibling as HTMLElement, MENU_WIDTH)}
      >
        {label}
        <span aria-hidden="true" className="text-xs text-zinc-500">
          ▾
        </span>
      </button>
      {/* A popover, so the browser closes it on Escape or a click elsewhere. */}
      <div
        id={id}
        popover="auto"
        className="fixed inset-auto m-0 w-56 rounded-lg border border-zinc-200 bg-white p-2 text-sm text-zinc-900 shadow-lg dark:border-zinc-700 dark:bg-zinc-900 dark:text-zinc-100"
      >
        <p className="px-1 pb-1 text-xs text-zinc-500">Theme</p>
        <div className="grid grid-cols-3 gap-1">
          {THEMES.map((item) => (
            <button
              key={item.id}
              className={`btn px-1 text-xs ${theme === item.id ? "btn-primary" : ""}`}
              aria-pressed={theme === item.id}
              onClick={() => chooseTheme(item.id)}
            >
              {item.label}
            </button>
          ))}
        </div>
        {onSignOut && (
          <button
            className="mt-2 w-full cursor-pointer border-t border-zinc-200 px-1 pt-2 text-left hover:text-blue-600 dark:border-zinc-700 dark:hover:text-blue-400"
            onClick={onSignOut}
          >
            Sign out
          </button>
        )}
      </div>
    </>
  );
}
